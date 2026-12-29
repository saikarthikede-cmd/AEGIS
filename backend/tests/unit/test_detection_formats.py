"""v1.2 Part B1: common secret/ID formats, with match and near-miss tests.

These are written from the formats (config, code, markup, CLI, SQL, prose), not
from any particular sentence. The reviewer tests with unseen values, so each rule
also has a near-miss that must stay clean.
"""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import Category
from app.privacy_engine.detectors import detect


def _categories(text: str) -> set[Category]:
    return {f.category for f in detect(text)}


# --- 1. PAN case-insensitive near its label ----------------------------------
def test_pan_lower_or_mixed_case_near_label() -> None:
    assert Category.PAN in _categories("PAN abcpe1234f on file")
    assert Category.PAN in _categories("the pan is AbCpE1234f here")
    assert Category.PAN in _categories("PAN: AbCde1234F noted")


def test_pan_lowercase_without_label_is_not_matched() -> None:
    # No label and not the standard uppercase shape: not a PAN.
    assert Category.PAN not in _categories("reference abcde1234f here")


# --- 2. Identifiers ending in a password word with no separator --------------
@pytest.mark.parametrize(
    "text",
    [
        "PGPASSWORD=Sup3rSecret!",
        "MYSQLPASSWORD=Sup3rSecret!",
        "dbpassword = Sup3rSecret!",
        "REDIS_PASSWORD=Sup3rSecret!",
        "AWS_SECRET=abcdEFGH1234",
        "sessiontoken=abcdEFGH1234",
        "myapikey=abcdEFGH1234",
    ],
)
def test_identifier_ends_with_password_word(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories(text), text


@pytest.mark.parametrize(
    "text",
    [
        "compass=North",
        "bypass=North",
        "monkey=North",
        "surpass=North",
        "hockey=North",
    ],
)
def test_english_words_ending_in_pass_or_key_are_not_credentials(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT not in _categories(text), text


# --- 3. => assignment (Ruby/PHP/Perl) ----------------------------------------
def test_hash_rocket_assignment() -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories('password => "Harbour-Lights-9"')
    assert Category.PASSWORD_ASSIGNMENT in _categories(":secret => 'Zebra!Passw0rd'")
    assert Category.PASSWORD_ASSIGNMENT in _categories("db_pass => Sup3rSecret!")


def test_hash_rocket_without_a_credential_name_is_not_matched() -> None:
    assert Category.PASSWORD_ASSIGNMENT not in _categories("name => 'Payments'")


# --- 4. XML / HTML tags and attributes ---------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "<password>Harbour-Lights-9</password>",
        "<token>abcdEFGH1234ijkl</token>",
        '<auth password="Harbour-Lights-9">',
        "<setting secret='Zebra!Passw0rd'/>",
        '<input type="hidden" name="apikey" value="abcdEFGH1234ijkl">',
    ],
)
def test_markup_tag_or_attribute_names_are_masked(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories(text), text


@pytest.mark.parametrize(
    "text",
    [
        "<p>The password policy is strict.</p>",
        "<title>Payments</title>",
        '<a href="https://example.com">link</a>',
    ],
)
def test_markup_without_a_credential_value_is_not_masked(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT not in _categories(text), text


# --- 5. Common config formats ------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "DB_PASSWORD=Sup3rSecret!",  # .env / shell
        "export DB_PASSWORD=Sup3rSecret!",  # shell export
        "password: Sup3rSecret!",  # YAML
        '"password": "Sup3rSecret!"',  # JSON
        "password = \"Sup3rSecret!\"",  # TOML / INI / properties
        "smtp.password=Sup3rSecret!",  # Java properties
        "ENV DB_PASSWORD=Sup3rSecret!",  # Dockerfile ENV
        "$env:DB_PASSWORD = 'Sup3rSecret!'",  # PowerShell
        "$env:DB_PASSWORD='Sup3rSecret!'",  # PowerShell (no spaces)
        "--password=Sup3rSecret!",  # CLI flag with =
        "--password Sup3rSecret!",  # CLI flag with space
        "X-Api-Key: abcdEFGH1234ijklMNOP",  # HTTP header
        "IDENTIFIED BY 'Sup3rSecret!'",  # SQL
    ],
)
def test_common_formats_are_masked(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories(text), text


def test_http_bearer_and_connection_string_have_their_own_categories() -> None:
    assert Category.BEARER_TOKEN in _categories("Authorization: Bearer abcdEFGH1234ijklMNOP")
    assert Category.CONNECTION_STRING in _categories(
        "postgresql://admin:Sup3rSecret!@db.internal:5432/prod"
    )


@pytest.mark.parametrize(
    "text",
    [
        "psql -p 5432 -h db.internal",  # a port, not a password
        "password policy is strict",
        "the -p option sets the port",
    ],
)
def test_cli_near_misses_are_not_masked(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT not in _categories(text), text


def test_database_client_dash_p_takes_a_value() -> None:
    # `-p X` is a password only next to a known database client.
    assert Category.PASSWORD_ASSIGNMENT in _categories("psql -U admin -p Sup3rSecret! db")
    assert Category.PASSWORD_ASSIGNMENT in _categories("mysql -p Sup3rSecret! app")


# --- 6. Value position: end of sentence, quotes, brackets, comma -------------
@pytest.mark.parametrize(
    "text",
    [
        "password=Sup3rSecret!",  # end of input
        "password=Sup3rSecret!.",  # end of sentence
        'password="Sup3rSecret!"',  # inside double quotes
        "password='Sup3rSecret!'",  # inside single quotes
        "password=(Sup3rSecret!)",  # inside brackets
        "password=Sup3rSecret!, next",  # followed by a comma
        "password=[Sup3rSecret!]",  # inside square brackets
    ],
)
def test_value_positions_are_masked(text: str) -> None:
    assert Category.PASSWORD_ASSIGNMENT in _categories(text), text
