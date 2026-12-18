"""One local worker; deliver results on the Qt GUI thread by polling a future."""
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, QTimer


class LocalJobs(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='shelfy-local')
        self.future = None
        self.callback = None
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.poll)

    @property
    def busy(self):
        return self.future is not None

    def start(self, task, callback):
        if self.busy:
            return False
        self.future = self.executor.submit(task)
        self.callback = callback
        self.timer.start()
        return True

    def poll(self):
        if not self.future or not self.future.done():
            return
        future, callback = self.future, self.callback
        self.future = self.callback = None
        self.timer.stop()
        try:
            result = future.result()
        except Exception as error:
            callback(None, error)
        else:
            callback(result, None)

    def shutdown(self):
        self.timer.stop()
        self.executor.shutdown(wait=True)
