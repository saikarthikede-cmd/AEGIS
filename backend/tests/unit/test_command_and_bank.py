"""Passwords in commands and bank accounts in less obvious places."""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import SECRET_CATEGORIES, Category
from app.privacy_engine.detectors import detect


def _hidden_as_secret(text: str, value: str) -> bool:
    start = text.index(value)
    covered = {
        i for f in detect(text) if f.category in SECRET_CATEGORIES for i in range(f.start, f.end)
    }
    return all(start + i in covered for i, c in enumerate(value) if c.isalnum())


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("curl -u deploy:Qm7xTa2p https://api.example.com/v1", "Qm7xTa2p"),
        ("curl --user 'deploy:blue sky 9' https://example.com", "blue sky 9"),
        ("curl -s -udeploy:Qm7xTa2p example.com", "Qm7xTa2p"),
        ("wget --user=bob --password=Qm7xTa2p ftp://files", "Qm7xTa2p"),
        ("mysql -u root -pQm7xTa2p shop", "Qm7xTa2p"),
        ("mysqldump -h db1 -u app -pKettle99x shop > out.sql", "Kettle99x"),
        ("sshpass -p 'Kettle99x' ssh ops@host", "Kettle99x"),
        ("redis-cli -h cache -a Kettle99x ping", "Kettle99x"),
        ("sqlcmd -S srv -U sa -P Kettle99x", "Kettle99x"),
        ("ldapsearch -D cn=admin -w Kettle99x -b dc=x", "Kettle99x"),
        ("docker login -u ci -p Kettle99x registry.local", "Kettle99x"),
        ("az login --service-principal -u app -p Kettle99x --tenant t", "Kettle99x"),
        ("smbclient //srv/share -U admin%Kettle99x", "Kettle99x"),
        ("7z a -pKettle99x backup.7z data", "Kettle99x"),
        ("zip -P Kettle99x backup.zip data", "Kettle99x"),
        ("openssl rsa -in a.pem -passin pass:Kettle99x", "Kettle99x"),
        ("net use Z: \\\\srv\\share Kettle99x /user:corp\\ravi", "Kettle99x"),
        ("git clone https://ravi:Kettle99x@git.example.com/repo.git", "Kettle99x"),
        ("sftp://backup:Kettle99x@10.0.0.9/dumps", "Kettle99x"),
    ],
)
def test_password_in_a_command_is_permanently_redacted(text: str, value: str) -> None:
    assert _hidden_as_secret(text, value)


@pytest.mark.parametrize(
    "text",
    [
        "docker run -u 1000:1000 -p 8080:80 nginx",
        "ssh -p 2222 ops@host",
        "mkdir -p build/output",
        "curl -u $USER:$TOKEN https://example.com",
        "curl -u admin https://example.com",
        "git clone https://git.example.com/repo.git",
        "redis-cli -a $REDIS_PASSWORD ping",
    ],
)
def test_commands_without_a_password_are_left_alone(text: str) -> None:
    assert not [f for f in detect(text) if f.category in SECRET_CATEGORIES], text


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("bank_account = 50100234567891", "50100234567891"),
        ('"beneficiaryAccountNo": "123456789012"', "123456789012"),
        ("acct_num,912010045678123", "912010045678123"),
        ("Send by NEFT to 30211098765 today", "30211098765"),
        ("RTGS credit 001234567890123 confirmed", "001234567890123"),
        ("IMPS to 9876501234567 failed", "9876501234567"),
        ("Pay 445566778899 HDFC0001234 by Friday", "445566778899"),
        ("HDFC0001234 | Ravi | 4455667788", "4455667788"),
    ],
)
def test_bank_account_is_found(text: str, value: str) -> None:
    assert _hidden_as_secret(text, value)


@pytest.mark.parametrize(
    "text",
    [
        "accounting_batch 123456789",
        "Order 445566778899 shipped on Friday",
        "discount_count = 123456789",
    ],
)
def test_long_numbers_without_banking_context_are_not_accounts(text: str) -> None:
    assert Category.BANK_ACCOUNT not in {f.category for f in detect(text)}, text
