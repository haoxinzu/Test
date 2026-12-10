class Engine:
    def __init__(self, store_path):
        raise NotImplementedError("implement the engine")

    def apply(self, txid, operations):
        raise NotImplementedError

    def snapshot(self, roots):
        raise NotImplementedError

    def close(self):
        raise NotImplementedError
