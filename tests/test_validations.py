import pytest

from app import is_valid_email, is_valid_username, register_user


def test_gmail_lowercase_local_and_domain():
    # valid: lowercase local and domain
    assert is_valid_email("user123@gmail.com")
    # invalid: uppercase letter in local-part
    assert not is_valid_email("User123@gmail.com")
    # invalid: uppercase GMAIL in domain
    assert not is_valid_email("user123@GMAIL.com")


def test_other_domains_allow_cases():
    # other domains remain permissive
    assert is_valid_email("User.Name+tag@Example.COM")


def test_register_user_rejects_bad_gmail():
    ok, msg = register_user("bob", "password", "User@gmail.com")
    assert not ok and "invalid email" in msg.lower()
