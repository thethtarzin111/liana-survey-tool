"""Port: the organisation's LianaMailer lists, to build a survey's send list.

The survey tool decides who gets a survey (leaving out contacts who got it already,
or another survey within the rest period); LianaMailer sends the newsletter to the
list made here. Adapters: the LianaMailer REST API, a demo fake for local development,
and "not set up". Errors are the contact directory's: DirectoryNotSetUp and
DirectoryUnavailable (ports.contact_directory), since both use the same API settings.
"""

from typing import Protocol


class MailingLists(Protocol):
    def lists(self) -> list[dict]:
        """The organisation's lists: [{"id": 12, "name": "Members", "members": 1200}]."""
        ...

    def members(self, list_id: int, limit: int) -> list[str]:
        """Contact ids on the list (as strings, like the links' r=), at most `limit`."""
        ...

    def emails(self, contact_ids: list[str]) -> dict[str, str]:
        """{contact id: email address} for the ids LianaMailer has an address for. Used
        only to fill a list; never stored."""
        ...

    def contact_by_email(self, email: str) -> str | None:
        """The contact id with this address, None when there is none."""
        ...

    def create_list(self, name: str, description: str) -> int:
        """Make a regular list; its id."""
        ...

    def add_to_list(self, list_id: int, emails: list[str]) -> None:
        """Put existing contacts, by address, on the list."""
        ...
