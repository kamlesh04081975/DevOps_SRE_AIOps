"""Tickets and messages. LocalTracker keeps them in the database and shows them on the dashboard."""


class LocalTracker:
    simulated = True

    def __init__(self, store):
        self.store = store

    def create(self, project, title, description="", change=False):
        return f"{project}-{self.store.next_number('ticket-' + project, 101)}"

    def comment(self, key, text):
        pass  # the incident's own message list already holds it

    def close(self, key):
        pass


class LocalNotifier:
    simulated = True

    def send(self, text):
        pass
