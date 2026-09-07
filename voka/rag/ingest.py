def ingest_documents(documents, store):
    for document in documents:
        store.add(document)
