"""Storage and messaging behind small interfaces, so everything runs on a laptop without a cloud.

blobs      BlobStore: put/get bytes by key. Local folder now; Cloud Storage in M1.
messaging  Publisher: publish a message to a topic. JSON-lines file now; Pub/Sub in M1.

Code that records or moves data depends on these Protocols only, never on a cloud SDK.
"""
