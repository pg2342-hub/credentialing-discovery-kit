import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
from common import npi_check_digit_ok, decide, role_for_taxonomy

MAP = {"checks": {k: {"use": True, "on_fail": "hold", "said": ""} for k in
       ["npi_format", "npi_in_registry", "name_match", "role_match", "oig_exclusion"]}}
MAP["checks"]["license_in_assignment_state"] = {"use": True, "on_fail": "reject", "accept_compact": True, "said": ""}
MAP["checks"]["oig_exclusion"]["on_fail"] = "reject"

def test_luhn():
    assert npi_check_digit_ok("1234567893")
    assert not npi_check_digit_ok("1234567894")
    assert not npi_check_digit_ok("123456789")

def test_roles():
    assert role_for_taxonomy("163W00000X") == "RN"
    assert role_for_taxonomy("363LF0000X") == "NP"
    assert role_for_taxonomy("207Q00000X") is None

def test_decide():
    ok = {k: "pass" for k in MAP["checks"]}
    assert decide(ok, MAP)["verdict"] == "clear"
    assert decide(ok | {"license_in_assignment_state": "compact"}, MAP)["verdict"] == "hold"
    m2 = {"checks": dict(MAP["checks"])}
    m2["checks"]["license_in_assignment_state"] = MAP["checks"]["license_in_assignment_state"] | {"accept_compact": False}
    assert decide(ok | {"license_in_assignment_state": "compact"}, m2)["verdict"] == "reject"
    assert decide(ok | {"name_match": "unclear", "oig_exclusion": "fail"}, MAP)["verdict"] == "reject"
    off = {"checks": dict(MAP["checks"]) | {"oig_exclusion": {"use": False, "on_fail": "reject", "said": ""}}}
    assert decide(ok | {"oig_exclusion": "fail"}, off)["verdict"] == "clear"
