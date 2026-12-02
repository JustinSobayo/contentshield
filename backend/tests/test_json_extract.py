from app.services.json_extract import parse_model_json


def test_parse_plain_object():
    data = parse_model_json('{"platform": "TikTok", "risk_level": "Low", "issues": []}')
    assert data["platform"] == "TikTok"


def test_parse_fenced_and_list():
    raw = """```json
[{"platform": "YouTube", "risk_level": "Medium", "issues": []}]
```"""
    data = parse_model_json(raw)
    assert data["platform"] == "YouTube"
