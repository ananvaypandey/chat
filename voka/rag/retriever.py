def retrieve(query: str, store, limit: int = 5):
    return store.search(query, limit=limit)
