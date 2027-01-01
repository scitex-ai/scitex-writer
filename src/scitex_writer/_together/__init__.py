"""TRIAL (operator, 28 Dec 2026): several people and AIs write in one text at the same time, over a WebSocket.

Meant to become a package of its own, so nothing here knows the Writer. No site serves it yet.

* ``_room``   one text, merged; the file on the disk stays the truth. Knows no web framework.
* ``_store``  where the text, the state and the record of a room lie.
* ``_door``   who comes in, who may write, and how much; asks the host again and again.
* ``_socket`` door, room and host as one ASGI application.
* ``_host``   asks a web application by an ordinary request of the same person.
* ``_ai``     an AI as a writer: own name, own cursor.
* ``_trial``  a server for 127.0.0.1 that puts both on a page.
"""

# Revision 2 negotiates split server frames and confirmation of deletions.
WIRE_REVISION = "2"
