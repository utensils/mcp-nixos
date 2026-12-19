"""Tests for bundled Agent Skills exposed over MCP (SEP-2640)."""

import builtins
import hashlib
from pathlib import Path
from unittest.mock import patch

import mcp_nixos.server as server_mod
import pytest
from fastmcp import Client, FastMCP
from mcp.shared.exceptions import MCPError

try:
    from fastmcp.skills import SkillsClientExtension
    from fastmcp.skills.provider import SkillsDirectoryProvider as _SkillsDirectoryProvider

    _HAS_SKILLS_PROVIDER = _SkillsDirectoryProvider is not None
except ImportError:
    SkillsClientExtension = None
    _HAS_SKILLS_PROVIDER = False

EXPECTED_SKILL_URIS: dict[str, set[str]] = {
    "mcp-nixos": {
        "skill://mcp-nixos/SKILL.md",
        "skill://mcp-nixos/references/recipes.md",
    },
    "nixos-option-verification": {
        "skill://nixos-option-verification/SKILL.md",
    },
    "nix-version-pinning": {
        "skill://nix-version-pinning/SKILL.md",
    },
}


@pytest.mark.unit
def test_skills_registered_on_server() -> None:
    assert server_mod._SKILLS_ENABLED is _HAS_SKILLS_PROVIDER
    skills_dir = Path(server_mod.__file__).parent / "skills"
    assert skills_dir.is_dir()
    for name in EXPECTED_SKILL_URIS:
        assert (skills_dir / name / "SKILL.md").is_file()


@pytest.mark.unit
@pytest.mark.skipif(not _HAS_SKILLS_PROVIDER, reason="Requires FastMCP >= 4.2")
@pytest.mark.asyncio
async def test_skills_list_get_and_read_over_mcp() -> None:
    assert SkillsClientExtension is not None
    async with Client(server_mod.mcp, extensions=[SkillsClientExtension()]) as client:
        listed = await client.list_skills()
        by_name = {s.frontmatter.name: s for s in listed}
        assert set(by_name) == set(EXPECTED_SKILL_URIS)

        for name, entry in by_name.items():
            assert entry.uri == f"skill://{name}/SKILL.md"
            assert entry.frontmatter.description.strip()
            assert entry.frontmatter.license == "MIT"

            fetched = await client.get_skill(entry.uri)
            assert fetched.uri == entry.uri
            assert isinstance(fetched.resources, list)
            assert {r.uri for r in fetched.resources} == EXPECTED_SKILL_URIS[name]

            for res in fetched.resources:
                contents = await client.read_resource(res.uri)
                assert contents
                raw = contents[0].text.encode("utf-8")
                expected_digest = f"sha256:{hashlib.sha256(raw).hexdigest()}"
                assert res.digest == expected_digest
                assert res.size == len(raw)

        # Unknown skill and path-traversal resource URIs must be rejected
        with pytest.raises(MCPError):
            await client.get_skill("skill://unknown/SKILL.md")
        with pytest.raises(MCPError):
            await client.read_resource("skill://mcp-nixos/../../server.py")


@pytest.mark.unit
@pytest.mark.skipif(not _HAS_SKILLS_PROVIDER, reason="Requires FastMCP >= 4.2")
@pytest.mark.asyncio
async def test_non_extension_client_tools_and_resources() -> None:
    async with Client(server_mod.mcp) as client:
        tools = await client.list_tools()
        assert {t.name for t in tools} == {"nix", "nix_versions"}

        resources = await client.list_resources()
        resource_uris = {str(r.uri) for r in resources}
        expected_all = set().union(*EXPECTED_SKILL_URIS.values()) | {
            f"skill://{name}/_manifest" for name in EXPECTED_SKILL_URIS
        }
        assert resource_uris == expected_all


@pytest.mark.unit
def test_register_skills_graceful_fallback_without_fastmcp_4_2() -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "fastmcp.skills.provider":
            raise ImportError("simulated FastMCP 4.0 without skills provider")
        return real_import(name, *args, **kwargs)

    dummy = FastMCP("dummy")
    initial_providers = len(dummy.providers)
    with patch.object(builtins, "__import__", side_effect=fake_import):
        assert server_mod._register_skills(dummy) is False
    assert len(dummy.providers) == initial_providers


@pytest.mark.unit
@pytest.mark.skipif(not _HAS_SKILLS_PROVIDER, reason="Requires FastMCP >= 4.2")
def test_register_skills_missing_or_empty_directory_returns_false(tmp_path: Path) -> None:
    dummy = FastMCP("dummy")
    initial_providers = len(dummy.providers)
    assert server_mod._register_skills(dummy, tmp_path / "does-not-exist") is False
    assert server_mod._register_skills(dummy, tmp_path) is False
    assert len(dummy.providers) == initial_providers
