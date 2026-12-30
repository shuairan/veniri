"""Tests for CLI entry points."""

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from typer import Exit
from typer.testing import CliRunner

from veniri.cli.init import DEFAULT_CONFIG, init
from veniri.cli.run import _build_processor, _run_loop, app
from veniri.config.config_loader import ConfigLoader


class TestInit:
    def test_creates_config_file(self, tmp_path):
        config_path = tmp_path / "config.kdl"
        init(config_path=config_path)
        assert config_path.exists()
        assert config_path.read_text() == DEFAULT_CONFIG

    def test_refuses_overwrite_without_force(self, tmp_path):
        config_path = tmp_path / "config.kdl"
        config_path.write_text("existing")
        with pytest.raises(Exit):
            init(config_path=config_path)
        assert config_path.read_text() == "existing"

    def test_overwrites_with_force(self, tmp_path):
        config_path = tmp_path / "config.kdl"
        config_path.write_text("old")
        init(config_path=config_path, force=True)
        assert config_path.read_text() == DEFAULT_CONFIG

    def test_creates_parent_directories(self, tmp_path):
        config_path = tmp_path / "deep" / "nested" / "config.kdl"
        init(config_path=config_path)
        assert config_path.exists()


class TestBuildProcessor:
    def test_returns_none_on_missing_config(self, tmp_path):
        loader = ConfigLoader(tmp_path / "nonexistent.kdl")
        niri = MagicMock()
        assert _build_processor(niri, loader) is None

    def test_returns_none_on_invalid_kdl(self, tmp_path):
        config_path = tmp_path / "bad.kdl"
        config_path.write_text("{{invalid kdl")
        loader = ConfigLoader(config_path)
        niri = MagicMock()
        assert _build_processor(niri, loader) is None

    @patch("veniri.cli.run.EventProcessor")
    def test_returns_processor_on_valid_config(self, mock_ep_cls, tmp_path):
        config_path = tmp_path / "config.kdl"
        config_path.write_text(
            'rules {\n    on "VnrWindowChangedMonitor" {\n        apply-default-column-width\n    }\n}\n',
        )
        loader = ConfigLoader(config_path)
        niri = MagicMock()
        mock_processor = MagicMock()
        mock_ep_cls.return_value = mock_processor

        result = _build_processor(niri, loader)
        assert result is mock_processor
        mock_processor.init_rules.assert_called_once()


class TestCheck:
    def _check(self, path):
        return CliRunner().invoke(app, ["check", "--config", str(path)])

    def test_valid_config(self, tmp_path):
        path = tmp_path / "config.kdl"
        path.write_text(
            'rules { on "WindowClosed" { spawn-sh "x"; }; }\n'
            'sequences { sequence { on "WindowClosed"; spawn-sh "x"; }; }\n',
        )
        result = self._check(path)
        assert result.exit_code == 0
        assert "1 rule, 1 sequence" in result.output

    def test_invalid_config(self, tmp_path):
        path = tmp_path / "config.kdl"
        path.write_text('rules { on "WindowClosd" { spawn-sh "x"; }; }\n')
        result = self._check(path)
        assert result.exit_code == 1
        assert "Unknown event 'WindowClosd'" in result.output

    def test_missing_config(self, tmp_path):
        result = self._check(tmp_path / "config.kdl")
        assert result.exit_code == 1
        assert "Config not found" in result.output


class TestRunLoop:
    CONFIG = 'rules { on "WindowClosed" { spawn-sh "x"; }; }\n'

    def _start(self, config_path, subscribe):
        niri = MagicMock()
        niri.asubscribe = subscribe
        return _run_loop(ConfigLoader(config_path), niri)

    def test_stops_when_niri_closes_the_stream(self, tmp_path):
        path = tmp_path / "config.kdl"
        path.write_text(self.CONFIG)

        async def subscribe():
            return
            yield

        with pytest.raises(ConnectionError):
            asyncio.run(asyncio.wait_for(self._start(path, subscribe), timeout=10))

    @pytest.mark.parametrize("symlinked", [False, True])
    def test_reloads_after_every_atomic_save(self, tmp_path, symlinked):
        """Editors replace the file on save. The last round checks that a broken config keeps the daemon alive."""
        real = tmp_path / "real" / "config.kdl"
        real.parent.mkdir()
        real.write_text(self.CONFIG)
        path = real
        if symlinked:
            path = tmp_path / "config.kdl"
            path.symlink_to(real)

        async def scenario():
            started = asyncio.Queue()

            async def subscribe():
                started.put_nowait(None)
                await asyncio.Event().wait()
                yield

            def save(text):
                new = real.with_suffix(".tmp")
                new.write_text(text)
                new.replace(real)

            async def save_until_reloaded():
                # The watcher starts asynchronously and may miss a save made before it is ready.
                while started.empty():
                    save(self.CONFIG)
                    await asyncio.wait({asyncio.ensure_future(asyncio.sleep(0.2))})
                while not started.empty():
                    started.get_nowait()

            loop = asyncio.create_task(self._start(path, subscribe))
            await started.get()
            await save_until_reloaded()
            for text in ("rulez {}", self.CONFIG):
                save(text)
            await save_until_reloaded()
            assert not loop.done()
            loop.cancel()
            await asyncio.wait({loop})

        asyncio.run(asyncio.wait_for(scenario(), timeout=20))
