"""Tests for bundled Agent Skills exposed over MCP (SEP-2640)."""

import builtins
import hashlib
from pathlib import Path
from unittest.mock import patch

import mcp_nixos.server as server_mod
import pytest
from fastmcp import Client, FastMCP

try:
    from fastmcp.skills import SkillsClientExtension
    from fastmcp.skills.provider import SkillsDirectoryProvider as _SkillsDirectoryProvider

    _HAS_SKILLS_PROVIDER = _SkillsDirectoryProvider is not None
except ImportError:
    SkillsClientExtension = None
    _HAS_SKILLS_PROVIDER = False

EXPECTED_SKILLS = {
    "mcp-nixos",
    "nixos-option-verification",
    "nix-version-pinning",
}


@pytest.mark.unit
def test_skills_registered_on_server() -> None:
    assert server_mod._SKILLS_ENABLED is _HAS_SKILLS_PROVIDER
    skills_dir = Path(server_mod.__file__).parent / "skills"
    assert skills_dir.is_dir()
    for name in EXPECTED_SKILLS:
        assert (skills_dir / name / "SKILL.md").is_file()


@pytest.mark.unit
@pytest.mark.skipif(not _HAS_SKILLS_PROVIDER, reason="Requires FastMCP >= 4.2")
@pytest.mark.asyncio
async def test_skills_list_get_and_read_over_mcp() -> None:
    assert SkillsClientExtension is not None
    async with Client(server_mod.mcp, extensions=[SkillsClientExtension()]) as client:
        listed = await client.list_skills()
        by_name = {s.frontmatter.name: s for s in listed}
        assert set(by_name) == EXPECTED_SKILLS

        for name, entry in by_name.items():
            assert entry.uri == f"skill://{name}/SKILL.md"
            assert entry.frontmatter.description.strip()
            assert entry.frontmatter.license == "MIT"

            fetched = await client.get_skill(entry.uri)
            assert fetched.uri == entry.uri
            assert fetched.resources

            for res in fetched.resources:
                contents = await client.read_resource(res.uri)
                assert contents
                raw = contents[0].text.encode("utf-8")
                expected_digest = f"sha256:{hashlib.sha256(raw).hexdigest()}"
                assert res.digest == expected_digest
                assert res.size == len(raw)

        # Verify supporting reference file is exposed in the mcp-nixos skill manifest
        mcp_skill = await client.get_skill("skill://mcp-nixos/SKILL.md")
        uris = {r.uri for r in mcp_skill.resources}
        assert "skill://mcp-nixos/SKILL.md" in uris
        assert "skill://mcp-nixos/references/recipes.md" in uris


@pytest.mark.unit
def test_register_skills_graceful_fallback_without_fastmcp_4_2() -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "fastmcp.skills.provider":
            raise ImportError("simulated FastMCP 4.0 without skills provider")
        return real_import(name, *args, **kwargs)

    dummy = FastMCP("dummy")
    with patch.object(builtins, "__import__", side_effect=fake_import):
        assert server_mod._register_skills(dummy) is False


@pytest.mark.unit
def test_register_skills_missing_directory_returns_false(tmp_path: Path) -> None:
    dummy = FastMCP("dummy")
    assert server_mod._register_skills(dummy, tmp_path / "does-not-exist") is False
