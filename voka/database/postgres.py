class PostgresDatabase:
    def __init__(self, connection_url: str):
        self.connection_url = connection_url

    def connect(self):
        raise NotImplementedError("Configure PostgreSQL before enabling persistence.")
