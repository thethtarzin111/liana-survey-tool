"""The LianaMailer lists adapter: positional v1 calls, signing, batches, the rate
limit and how answers are read."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from liana_connector.adapters.lianamailer.lists import (
    DemoLists,
    LianaMailerLists,
    NoLists,
    Throttle,
)
from liana_connector.factory import build_mailing_lists
from liana_connector.ports.contact_directory import DirectoryNotSetUp, DirectoryUnavailable
from liana_survey_shared.config import Settings

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


class FakeMailer:
    """Answers each method from `results`; records (method, params, headers)."""

    def __init__(self, results, status=200):
        self.results = results
        self.status = status
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[1]
        params = json.loads(request.content)
        self.calls.append((method, params, request.headers))
        result = self.results[method]
        if callable(result):
            result = result(params)
        return httpx.Response(self.status, json={"succeed": True, "result": result})


class Clock:
    def __init__(self):
        self.t = 0.0
        self.slept = []

    def sleep(self, seconds):
        self.slept.append(round(seconds, 2))
        self.t += seconds

    def __call__(self):
        return self.t


def client(fake, clock=None):
    clock = clock or Clock()
    return LianaMailerLists(
        "rest.lianamailer.com",
        "123",
        "secret",
        http=httpx.Client(transport=httpx.MockTransport(fake)),
        now=lambda: NOW,
        throttle=Throttle(sleep=clock.sleep, clock=clock),
    )


def test_calls_are_signed_and_positional():
    fake = FakeMailer(
        {
            "getMailingLists": [
                {"id": 12, "name": "Members", "members": "120"},
                {"id": 13, "name": "Old", "deleted": 1},
            ]
        }
    )
    assert client(fake).lists() == [{"id": 12, "name": "Members", "members": 120}]
    ((method, params, headers),) = fake.calls
    assert (method, params) == ("getMailingLists", [0])
    assert headers["Authorization"].startswith("EUR 123:")
    assert headers["Date"] == "2026-11-29T12:00:00+00:00"


def test_members_are_read_in_batches():
    ids = list(range(1, 2501))

    def page(params):
        _, start, num, *_ = params
        return ids[start : start + num]

    fake = FakeMailer({"getMailingListMembers": page})
    found = client(fake).members(12, 10001)
    assert found == [str(i) for i in ids]
    assert [c[1][:3] for c in fake.calls] == [[12, 0, 1000], [12, 1000, 1000], [12, 2000, 1000]]
    # The limit is respected, so a too large list is noticed without reading it all.
    assert len(client(FakeMailer({"getMailingListMembers": page})).members(12, 5)) == 5


def test_requests_are_spaced_to_four_a_second():
    clock = Clock()
    fake = FakeMailer({"getMailingLists": []})
    lists = client(fake, clock)
    lists.lists()
    lists.lists()
    assert clock.slept == [0.25]


def test_one_throttle_spaces_every_request():
    """A client is built per request, so the spacing must be shared between them."""
    clock = Clock()
    throttle = Throttle(sleep=clock.sleep, clock=clock)
    fake = FakeMailer({"getMailingLists": []})
    for _ in range(3):
        LianaMailerLists(
            "h",
            "u",
            "s",
            http=httpx.Client(transport=httpx.MockTransport(fake)),
            throttle=throttle,
        ).lists()
    assert clock.slept == [0.25, 0.25]


def test_only_ascii_digits_are_contact_ids():
    fake = FakeMailer({"getRecipientList": [["member", "email"], [10, "a@example.com"]]})
    assert client(fake).emails(["10", "²", "１２"]) == {"10": "a@example.com"}
    assert fake.calls[0][1] == [[10]]


def test_emails_come_from_the_recipient_table():
    table = [
        ["member", "email", "sms", "property"],
        [10, "Anna@Example.com", "", {}],
        [11, "", "", {}],
    ]
    fake = FakeMailer({"getRecipientList": table})
    assert client(fake).emails(["10", "11", "x"]) == {"10": "anna@example.com"}
    assert fake.calls[0][1] == [[10, 11]]


def test_a_list_is_made_and_filled_in_batches():
    fake = FakeMailer({"createMailingList": 77, "importJSONToMailingList": True})
    lists = client(fake)
    assert lists.create_list("Survey tool: X", "Made by the survey tool") == 77
    emails = [f"c{i}@example.com" for i in range(1500)]
    lists.add_to_list(77, emails)
    create, first, second = fake.calls
    assert create[1] == [
        "Survey tool: X",
        "Made by the survey tool",
        False,
        None,
        None,
        None,
        None,
        None,
    ]
    assert first[1][0] == 77 and len(json.loads(first[1][1])) == 1000
    assert len(json.loads(second[1][1])) == 500


def test_a_contact_is_found_by_email():
    fake = FakeMailer(
        {"getRecipientByEmail": {"recipient": {"id": 4084399, "email": "a@example.com"}}}
    )
    assert client(fake).contact_by_email("a@example.com") == "4084399"
    assert fake.calls[0][1] == ["a@example.com", False]


@pytest.mark.parametrize(
    "status, error",
    [
        (401, DirectoryNotSetUp),
        (429, DirectoryUnavailable),
        (503, DirectoryUnavailable),
        (400, DirectoryUnavailable),
    ],
)
def test_errors(status, error):
    with pytest.raises(error):
        client(FakeMailer({"getMailingLists": []}, status=status)).lists()


def test_a_refused_call_is_an_error():
    def refused(request):
        return httpx.Response(200, json={"succeed": False, "message": "no"})

    lists = LianaMailerLists(
        "h",
        "u",
        "s",
        http=httpx.Client(transport=httpx.MockTransport(refused)),
        throttle=Throttle(sleep=lambda _: None),
    )
    with pytest.raises(DirectoryUnavailable):
        lists.create_list("x", "y")
    # An unknown address is "not found", not an error.
    assert lists.contact_by_email("nobody@example.com") is None


@pytest.mark.parametrize("status", [429, 503])
def test_an_outage_is_not_an_unknown_address(status):
    with pytest.raises(DirectoryUnavailable):
        client(FakeMailer({"getRecipientByEmail": {}}, status=status)).contact_by_email(
            "a@example.com"
        )


def test_an_unreachable_lianamailer_is_not_an_unknown_address():
    def down(request):
        raise httpx.ConnectError("down")

    lists = LianaMailerLists(
        "h",
        "u",
        "s",
        http=httpx.Client(transport=httpx.MockTransport(down)),
        throttle=Throttle(sleep=lambda _: None),
    )
    with pytest.raises(DirectoryUnavailable):
        lists.contact_by_email("a@example.com")


def test_the_demo_and_not_set_up():
    demo = DemoLists()
    assert {"id": 501, "name": "Members (demo)", "members": 40} in demo.lists()
    assert demo.contact_by_email("contact.10001@example.com") == "10001"
    with pytest.raises(DirectoryNotSetUp):
        NoLists().lists()
    assert isinstance(build_mailing_lists(Settings(lianamailer_api_host="")), NoLists)
    assert isinstance(
        build_mailing_lists(Settings(lianamailer_api_host="demo", auth_mode="dev")), DemoLists
    )
    assert isinstance(
        build_mailing_lists(Settings(lianamailer_api_host="demo", auth_mode="gateway")), NoLists
    )
    real = build_mailing_lists(
        Settings(
            lianamailer_api_host="rest.lianamailer.com",
            lianamailer_api_user="1",
            lianamailer_api_secret="s",
        )
    )
    assert isinstance(real, LianaMailerLists)


def test_invalid_customer_on_a_list_call_is_a_setting_to_fix():
    def invalid(request):
        return httpx.Response(200, text="Invalid customer")

    lists = LianaMailerLists(
        "h",
        "u",
        "s",
        http=httpx.Client(transport=httpx.MockTransport(invalid)),
        throttle=Throttle(sleep=lambda _: None),
    )
    with pytest.raises(DirectoryNotSetUp, match=r'"Invalid customer" \(HTTP 200\)'):
        lists.lists()
