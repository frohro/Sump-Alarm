"""
Simple test for mybase64 module
"""

from mybase64 import b64encode

def test_base64():
    # Test cases
    print("Testing base64 encoding...")

    test_strings = [
        "hello",
        "test123",
        "user@example.com",
        "abcd efgh ijkl mnop",
    ]

    expected_outputs = [
        "aGVsbG8=",
        "dGVzdDEyMw==",
        "dXNlckBleGFtcGxlLmNvbQ==",
        "YWJjZCBlZmdoIGlqa2wgbW5vcA==",
    ]

    for i, test_str in enumerate(test_strings):
        encoded = b64encode(test_str)
        print(f"Input: {test_str}")
        print(f"Output: {encoded}")
        print(f"Expected: {expected_outputs[i]}")
        print(f"Match: {encoded == expected_outputs[i]}\n")

    print("Test completed")

# Run test when imported
test_base64()
