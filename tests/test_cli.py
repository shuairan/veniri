"""Tests for CLI entry points."""

from unittest.mock import MagicMock, patch

import pytest
from typer import Exit

from veniri.cli.init import DEFAULT_CONFIG, init
from veniri.cli.run import _build_processor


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
        from veniri.config.config_loader import ConfigLoader

        loader = ConfigLoader(tmp_path / "nonexistent.kdl")
        niri = MagicMock()
        assert _build_processor(niri, loader) is None

    def test_returns_none_on_invalid_kdl(self, tmp_path):
        from veniri.config.config_loader import ConfigLoader

        config_path = tmp_path / "bad.kdl"
        config_path.write_text("{{invalid kdl")
        loader = ConfigLoader(config_path)
        niri = MagicMock()
        assert _build_processor(niri, loader) is None

    @patch("veniri.cli.run.EventProcessor")
    def test_returns_processor_on_valid_config(self, mock_ep_cls, tmp_path):
        from veniri.config.config_loader import ConfigLoader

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
