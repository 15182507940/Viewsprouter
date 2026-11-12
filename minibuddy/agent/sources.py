"""数据源抽象：文件 / 粘贴，插件预留（策略模式）。"""
import csv


class RecordSource:
    def read(self):
        raise NotImplementedError


class FileSource(RecordSource):
    def __init__(self, path):
        self.path = path

    def read(self):
        with open(self.path, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))


class PasteSource(RecordSource):
    def __init__(self, text):
        self.text = text

    def read(self):
        import io
        return list(csv.DictReader(io.StringIO(self.text)))


class PluginSource(RecordSource):
    """插件接入点预留，因平台协议限制未纳入交付。"""
    def read(self):
        raise NotImplementedError("插件数据源未实现：受平台协议限制，本期仅支持文件/粘贴")