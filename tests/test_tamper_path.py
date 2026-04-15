"""
Tamper test for the integrity sealing mechanism.

This test demonstrates that the integrity seal properly fails when the
payload is modified, proving the integrity layer is not ornamental.
"""

from structura_sentinel.core.integrity_verify import (
    sha256_hex_for_object,
    verify_sha256_hex,
)


def test_tamper_detection() -> None:
    # 1. Create an original payload
    payload = {
        "assessment_id": "beep-001",
        "risk_level": "CRITICAL",
        "scores": [0.95, 0.99, 1.0],
        "metadata": {"version": 1},
    }

    # 2. Seal the payload
    expected_hash = sha256_hex_for_object(payload)

    # 3. Verify original (should pass)
    assert verify_sha256_hex(payload, expected_hash) is True, "Original payload should verify correctly."

    # 4. Tamper with the payload
    tampered_payload = payload.copy()
    tampered_payload["risk_level"] = "LOW"  # Change from CRITICAL to LOW

    # 5. Verify tampered (should fail)
    assert verify_sha256_hex(tampered_payload, expected_hash) is False, "Tampered payload should fail verification."

    # 6. Tamper with a nested object
    tampered_payload_2 = payload.copy()
    tampered_payload_2["metadata"] = {"version": 2}
    
    assert verify_sha256_hex(tampered_payload_2, expected_hash) is False, "Nested tampering should fail verification."
