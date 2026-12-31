"""Unit tests for the shared HTML option catalogue cache, scoring, and sources."""

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import pytest
from mcp_nixos.caches import HtmlOptionsCache, darwin_cache, home_manager_cache
from mcp_nixos.config import APIError
from mcp_nixos.sources.base import (
    _browse_options,
    _info_html_options,
    _search_html_options,
    _stats_html_options,
)
from mcp_nixos.utils import _extract_inline_text, _extract_option_fields, score_option_match

# The GH #190 scenario: alphabetically-earlier substring matches used to crowd
# out the programs.git.* namespace for the query "git".
GIT_OPTIONS = [
    {"name": "programs.bun.enableGitIntegration", "description": "Enable Git integration.", "type": "boolean"},
    {"name": "programs.delta.enableGitIntegration", "description": "Enable Git integration.", "type": "boolean"},
    {"name": "programs.diff-so-fancy.enableGitIntegration", "description": "Git integration.", "type": "boolean"},
    {"name": "programs.difftastic.enableGitIntegration", "description": "Git integration.", "type": "boolean"},
    {"name": "programs.git.enable", "description": "Whether to enable Git.", "type": "boolean"},
    {"name": "programs.git.userName", "description": "Default user name to use.", "type": "null or string"},
    {"name": "services.syncthing.enable", "description": "Whether to enable Syncthing.", "type": "boolean"},
]


def make_cache(options: list[dict[str, str]] | None = None) -> HtmlOptionsCache:
    cache = HtmlOptionsCache("https://example.invalid/options.html", "Home Manager")
    cache.options = options if options is not None else list(GIT_OPTIONS)
    return cache


@pytest.mark.unit
class TestScoreOptionMatch:
    """Test the shared option match scorer."""

    def test_exact_match_scores_highest(self):
        assert score_option_match("programs.git.enable", "", "programs.git.enable") == 100

    def test_leading_path_prefix(self):
        assert score_option_match("programs.git.enable", "", "programs.git") == 80

    def test_full_path_segment_beats_name_substring(self):
        segment = score_option_match("programs.git.enable", "", "git")
        substring = score_option_match("programs.bun.enableGitIntegration", "", "git")
        assert segment == 69
        assert substring == 60
        assert segment > substring

    def test_earlier_segment_beats_deeper_segment(self):
        module = score_option_match("programs.git.enable", "", "git")
        nested = score_option_match("programs.difftastic.git.enable", "", "git")
        assert module == 69
        assert nested == 68
        assert module > nested

    def test_multi_segment_mid_path_match(self):
        assert score_option_match("vim.languages.nix.enable", "", "languages.nix") == 69

    def test_description_match_scores_lowest(self):
        assert score_option_match("services.syncthing.enable", "Whether to enable Git hooks.", "git hooks") == 20

    def test_no_match_scores_zero(self):
        assert score_option_match("programs.firefox.enable", "Browser.", "git") == 0

    def test_empty_query_scores_zero(self):
        assert score_option_match("programs.git.enable", "anything", "") == 0

    def test_case_insensitive(self):
        assert score_option_match("programs.Git.enable", "", "GIT") == 69


@pytest.mark.unit
class TestHtmlOptionsCache:
    """Test the process-local HTML option catalogue cache."""

    def test_fetches_once_and_caches(self):
        cache = HtmlOptionsCache("https://example.invalid/options.html", "Home Manager")
        with patch("mcp_nixos.caches.parse_html_options", return_value=list(GIT_OPTIONS)) as mock_parse:
            first = cache.get_options()
            second = cache.get_options()
        assert first is second
        mock_parse.assert_called_once_with("https://example.invalid/options.html", limit=None)

    def test_empty_catalogue_raises_and_is_not_cached(self):
        cache = HtmlOptionsCache("https://example.invalid/options.html", "nix-darwin")
        with patch("mcp_nixos.caches.parse_html_options", return_value=[]):
            with pytest.raises(APIError, match="no options found"):
                cache.get_options()
        assert cache.options is None

    def test_concurrent_first_calls_share_one_catalogue(self):
        cache = HtmlOptionsCache("https://example.invalid/options.html", "Home Manager")
        start = Barrier(8)

        def parse(*args, **kwargs):
            # Model blocking network I/O so the other callers encounter a cold cache.
            time.sleep(0.05)
            return list(GIT_OPTIONS)

        def load(_):
            start.wait(timeout=5)
            return cache.get_options()

        with patch("mcp_nixos.caches.parse_html_options", side_effect=parse) as mock_parse:
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(load, range(8)))

        mock_parse.assert_called_once_with(cache.url, limit=None)
        assert all(result is results[0] for result in results)

    def test_failed_load_can_be_retried(self):
        cache = HtmlOptionsCache("https://example.invalid/options.html", "Home Manager")
        with patch("mcp_nixos.caches.parse_html_options", side_effect=[APIError("offline"), list(GIT_OPTIONS)]):
            with pytest.raises(APIError, match="offline"):
                cache.get_options()
            assert cache.get_options() == GIT_OPTIONS

    def test_module_singletons_exist(self):
        assert home_manager_cache.display_name == "Home Manager"
        assert darwin_cache.display_name == "nix-darwin"


@pytest.mark.unit
class TestSearchRanking:
    """Test ranked search over a cached catalogue (GH #190 regression)."""

    def test_direct_namespace_outranks_substring_matches(self):
        result = _search_html_options(make_cache(), "git", 5)
        lines = [line for line in result.splitlines() if line.startswith("* ")]
        assert lines[0] == "* programs.git.enable"
        assert lines[1] == "* programs.git.userName"
        assert "enableGitIntegration" in result

    def test_limit_truncates_after_ranking(self):
        result = _search_html_options(make_cache(), "git", 2)
        assert "Found 2 Home Manager options matching 'git':" in result
        assert "programs.git.enable" in result
        assert "enableGitIntegration" not in result

    def test_exact_path_query_ranks_first(self):
        result = _search_html_options(make_cache(), "programs.git.enable", 5)
        lines = [line for line in result.splitlines() if line.startswith("* ")]
        assert lines[0] == "* programs.git.enable"

    def test_no_matches(self):
        result = _search_html_options(make_cache(), "zzznotfound", 5)
        assert result == "No Home Manager options found matching 'zzznotfound'"

    def test_api_error_returns_error_text(self):
        cache = HtmlOptionsCache("https://example.invalid/options.html", "Home Manager")
        with patch.object(cache, "get_options", side_effect=APIError("boom")):
            result = _search_html_options(cache, "git", 5)
        assert result.startswith("Error")
        assert "boom" in result


@pytest.mark.unit
class TestInfoHtmlOptions:
    """Test option detail lookup over a cached catalogue."""

    def test_exact_option(self):
        result = _info_html_options(make_cache(), "programs.git.enable")
        assert "Option: programs.git.enable" in result
        assert "Type: boolean" in result
        assert "Description: Whether to enable Git." in result

    def test_not_found_with_suggestions(self):
        result = _info_html_options(make_cache(), "programs.git")
        assert "NOT_FOUND" in result
        assert "programs.git.enable" in result

    def test_not_found_without_suggestions(self):
        result = _info_html_options(make_cache(), "zzznotfound")
        assert "NOT_FOUND" in result
        assert "Similar" not in result


@pytest.mark.unit
class TestStatsHtmlOptions:
    """Test stats over a cached catalogue."""

    def test_counts_and_categories(self):
        result = _stats_html_options(make_cache())
        assert "Home Manager Statistics:" in result
        assert "* Total options: 7" in result
        assert "- programs: 6" in result


@pytest.mark.unit
class TestBrowseOptionsCached:
    """Test prefix browsing backed by the catalogue caches."""

    def test_browse_prefix(self):
        with patch.object(home_manager_cache, "get_options", return_value=list(GIT_OPTIONS)):
            result = _browse_options("home-manager", "programs.git")
        assert "Home Manager options with prefix 'programs.git' (2 found):" in result
        assert "* programs.git.enable" in result
        assert "* programs.git.userName" in result

    @pytest.mark.parametrize(("source", "cache"), [("home-manager", home_manager_cache), ("darwin", darwin_cache)])
    def test_browse_prefix_with_trailing_dot(self, source, cache):
        options = [*GIT_OPTIONS, {"name": "programs.gitui.enable", "description": "", "type": "boolean"}]
        with patch.object(cache, "get_options", return_value=options):
            result = _browse_options(source, "programs.git.")
        assert "* programs.git.enable" in result
        assert "* programs.git.userName" in result
        assert "programs.gitui" not in result

    def test_browse_categories(self):
        with patch.object(darwin_cache, "get_options", return_value=list(GIT_OPTIONS)):
            result = _browse_options("darwin", "")
        assert "nix-darwin categories" in result
        assert "* programs (6 options)" in result

    def test_browse_prefix_truncates_long_listings(self):
        many = [{"name": f"programs.git.alias{i:03}", "description": "", "type": "string"} for i in range(150)]
        with patch.object(home_manager_cache, "get_options", return_value=many):
            result = _browse_options("home-manager", "programs.git")
        assert "(150 found)" in result
        assert "... and 50 more options" in result

    def test_browse_prefix_no_matches(self):
        with patch.object(home_manager_cache, "get_options", return_value=list(GIT_OPTIONS)):
            result = _browse_options("home-manager", "zzz")
        assert result == "No Home Manager options found with prefix 'zzz'"


@pytest.mark.unit
class TestCategoryConsistency:
    """Stats and browse must agree on what counts as a category."""

    OPTIONS = [
        {"name": "programs.git.enable", "description": "", "type": "boolean"},
        {"name": "programs.zsh.enable", "description": "", "type": "boolean"},
        {"name": "services.gpg-agent.enable", "description": "", "type": "boolean"},
        {"name": "uninstall", "description": "dot-less option", "type": "boolean"},
        {"name": "lib", "description": "dot-less option", "type": "attrs"},
        {"name": "sshAuthSock.enable", "description": "camelCase top level", "type": "boolean"},
    ]

    def test_stats_and_browse_report_the_same_category_count(self):
        from mcp_nixos.sources.base import _browse_options, _stats_html_options

        with patch.object(home_manager_cache, "get_options", return_value=list(self.OPTIONS)):
            stats = _stats_html_options(home_manager_cache)
            browse = _browse_options("home-manager", "")
        assert "* Categories: 2" in stats
        assert "categories (2 total)" in browse
        assert "uninstall" not in stats and "sshAuthSock" not in stats


@pytest.mark.unit
class TestDocbookTypeParsing:
    """nix-darwin's DocBook manual splits the Type label and value across elements."""

    HTML = """
    <html><body><dl>
      <dt><span class="term"><a id="opt-system.defaults.dock.autohide"></a>
        <code class="option">system.defaults.dock.autohide</code></span></dt>
      <dd>
        <p>Whether to automatically hide and show the dock. The default is false.</p>
        <p><span class="emphasis"><em>Type:</em></span>
          null or boolean</p>
        <p><span class="emphasis"><em>Default:</em></span></p>
        <pre><code class="programlisting nix">null</code></pre>
      </dd>
    </dl></body></html>
    """

    def test_breaks_separate_words_but_inline_code_keeps_punctuation(self):
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(
            "<p>Enable<br/>logging with <code>foo</code>.</p>"
            "<dl><dt>Details</dt><dd><p>First</p><p>Second</p></dd></dl>",
            "html.parser",
        )
        fields = _extract_option_fields(soup.find_all(["p", "dl"], recursive=False))
        assert fields["description"] == "Enable logging with foo.\n\n- Details: First Second"

    @pytest.mark.parametrize("prefix", ["", "system.defaults.dock."])
    def test_type_is_extracted_from_docbook_paragraph(self, prefix):
        from unittest.mock import Mock

        from mcp_nixos.utils import parse_html_options

        resp = Mock(content=self.HTML.encode(), raise_for_status=Mock())
        with patch("mcp_nixos.utils.HTTP.get", return_value=resp):
            options = parse_html_options("https://nix-darwin.github.io/nix-darwin/manual/index.html", prefix=prefix)
        assert options == [
            {
                "name": "system.defaults.dock.autohide",
                "description": "Whether to automatically hide and show the dock. The default is false.",
                "type": "null or boolean",
                "default": "null",
            }
        ]

    def test_ignores_nested_dt_values_inside_option_descriptions(self):
        """nix-darwin descriptions contain nested <dl>/<dt> enum lists (Background, Standard)."""
        from unittest.mock import Mock

        from mcp_nixos.utils import parse_html_options

        html = """
        <html><body><dl class="variablelist">
          <dt><span class="term"><a id="opt-launchd.agents._name_.serviceConfig.ProcessType"></a>
            <code class="option">launchd.agents.&lt;name&gt;.serviceConfig.ProcessType</code></span></dt>
          <dd>
            <p>Describes the intended purpose of the job.</p>
            <p>Supported values include:</p>
            <dl class="variablelist">
              <dt><span class="term">Background</span></dt>
              <dd><p>Background jobs.</p></dd>
              <dt><span class="term">Standard</span></dt>
              <dd><p>Standard jobs.</p></dd>
            </dl>
            <p><span class="emphasis"><em>Type:</em></span> null or string</p>
            <p><span class="emphasis"><em>Default:</em></span></p>
            <pre><code>null</code></pre>
            <p><span class="emphasis"><em>Example:</em></span></p>
            <pre><code>"Background"</code></pre>
          </dd>
        </dl></body></html>
        """
        resp = Mock(content=html.encode(), raise_for_status=Mock())
        with patch("mcp_nixos.utils.HTTP.get", return_value=resp):
            options = parse_html_options("https://nix-darwin.github.io/nix-darwin/manual/index.html", limit=None)

        assert [o["name"] for o in options] == ["launchd.agents.<name>.serviceConfig.ProcessType"]
        assert "Supported values include:" in options[0]["description"]
        assert "- Background: Background jobs." in options[0]["description"]
        assert "- Standard: Standard jobs." in options[0]["description"]
        assert options[0]["default"] == "null"
        assert options[0]["example"] == '"Background"'

    def test_home_manager_reconstructs_dunder_option_names_and_full_descriptions(self):
        """mdBook turns __config__ into <strong>config</strong> and descriptions must not be cut at 200 chars."""
        from unittest.mock import Mock

        from mcp_nixos.utils import parse_html_options

        long_para = "A" * 260
        opt_id = "opt-programs.nvchecker.settings.__config__.newver"
        heading_text = "programs.nvchecker.settings.<strong>config</strong>.newver"
        html = f"""
        <html><body>
        <h2 id="{opt_id}">
          <a class="header" href="#{opt_id}">{heading_text}</a>
        </h2>
        <p>{long_para}</p>
        <p>Second paragraph with <code>nil</code>.</p>
        <p><em>Type:</em> null or string</p>
        <p><em>Default:</em></p>
        <pre><code>null</code></pre>
        <p><em>Example:</em></p>
        <pre><code>"new_ver.json"</code></pre>
        </body></html>
        """
        resp = Mock(content=html.encode(), raise_for_status=Mock())
        with patch("mcp_nixos.utils.HTTP.get", return_value=resp):
            options = parse_html_options("https://nix-community.github.io/home-manager/options.xhtml", limit=None)

        assert options == [
            {
                "name": "programs.nvchecker.settings.__config__.newver",
                "description": f"{long_para}\n\nSecond paragraph with nil.",
                "type": "null or string",
                "default": "null",
                "example": '"new_ver.json"',
            }
        ]

        # Info preserves full description + Default/Example; search truncates with ellipsis.
        cache = make_cache(options)
        info = _info_html_options(cache, "programs.nvchecker.settings.__config__.newver")
        assert long_para in info
        assert "Second paragraph with nil." in info
        assert "Default: null" in info
        assert 'Example: "new_ver.json"' in info

        search = _search_html_options(cache, "newver", 5)
        assert ("A" * 200) + "..." in search


@pytest.mark.unit
class TestExtractInlineText:
    """Direct unit tests for block boundaries and non-content node handling."""

    @pytest.mark.parametrize(
        ("html", "expected"),
        [
            ("<p>Enable<br/>logging with <code>foo</code>.</p>", "Enable logging with foo."),
            (
                "<p>Use (<code>foo</code>), <em>bar</em>, <strong>baz</strong>, "
                "and <a href='#'><span>qux</span></a>.</p>",
                "Use (foo), bar, baz, and qux.",
            ),
            ("<dd><p>First</p><p>Second</p></dd>", "First Second"),
            ("<dd><p>First</p>Second</dd>", "First Second"),
            ("<dd>First<p>Second</p></dd>", "First Second"),
            ("<li><p>Intro:</p><pre><code>foo = 1;</code></pre></li>", "Intro: foo = 1;"),
            ("<li>First<ul><li>Second</li><li>Third</li></ul></li>", "First Second Third"),
            ("<li><p>First</p><ul><li>Second</li><li>Third</li></ul></li>", "First Second Third"),
            ("<dd><div>First</div><div>Second</div></dd>", "First Second"),
            ("<dd><p>Before</p><blockquote>Quoted</blockquote>After</dd>", "Before Quoted After"),
            ("<dd><dl><dt>Term</dt><dd>Desc</dd></dl></dd>", "Term Desc"),
            (
                "<dd>Intro<table><caption>Title</caption><tr><th>Key</th><th>Val</th></tr><tr><td>a</td><td>b</td></tr></table></dd>",
                "Intro Title Key Val a b",
            ),
            ("<dd><details><summary>Sum</summary>Body</details>After</dd>", "Sum Body After"),
            ("<dd><section>Sec1</section><section>Sec2</section><hr/>End</dd>", "Sec1 Sec2 End"),
            ("<p>Hello&nbsp;<code>world</code><!-- ignored -->!</p>", "Hello world!"),
            ("<p>Hello <![CDATA[world]]></p>", "Hello world"),
            ("<p>Hello<script>ignored()</script><style>p{}</style> world</p>", "Hello world"),
            ("<p>foo<template><p>Hidden</p></template>bar</p>", "foobar"),
        ],
    )
    def test_inline_text_boundaries_and_node_types(self, html: str, expected: str):
        from bs4 import BeautifulSoup
        from bs4.element import Tag

        tag = BeautifulSoup(html, "html.parser").find()
        assert isinstance(tag, Tag)
        assert _extract_inline_text(tag) == expected

    def test_deeply_nested_html_does_not_hit_recursion_limit(self):
        from bs4 import BeautifulSoup
        from bs4.element import Tag

        html = "<div>" * 1200 + "ok" + "</div>" * 1200
        tag = BeautifulSoup(html, "html.parser").find()
        assert isinstance(tag, Tag)
        assert _extract_inline_text(tag) == "ok"
