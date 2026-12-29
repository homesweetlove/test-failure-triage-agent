import json
from pathlib import Path
from scripts.build_playground import build


def test_browser_matches_current_python():
    path = Path(__file__).resolve().parents[1] / "docs/play/bundle.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == json.loads(build())
    expected = dict(pytest="type_mismatch", Jest="null_reference", Go="index_error",
                    Rust="assertion_failure")
    for name, category in expected.items():
        result = data["examples"][name]["report"]
        assert result["category"] == category and result["verified"] is False
