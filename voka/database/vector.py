class VectorStore:
    def add(self, document):
        raise NotImplementedError("Configure a vector database before enabling RAG.")

    def search(self, query: str, limit: int = 5):
        raise NotImplementedError("Configure a vector database before enabling RAG.")
