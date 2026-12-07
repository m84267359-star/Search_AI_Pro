import subprocess
import threading
import time


MAX_STDOUT = 1024 * 1024
MAX_STDERR = 64 * 1024


class WorkerOutputError(ValueError):
    pass


def bounded_worker_run(
    command,
    *,
    input,
    capture_output=True,
    text=True,
    encoding="utf-8",
    timeout=100
):

    stdout = bytearray()
    stderr = bytearray()

    exceeded = threading.Event()
    failed = threading.Event()

    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    def read_stream(stream, buffer, limit):

        try:

            while True:

                chunk = stream.read1(8192)

                if not chunk:
                    break

                if len(buffer) + len(chunk) > limit:

                    exceeded.set()
                    return

                buffer.extend(chunk)

        except (OSError, ValueError):

            failed.set()

    def write_input():

        try:

            process.stdin.write(input.encode(encoding))
            process.stdin.close()

        except (OSError, ValueError):

            failed.set()

    threads = [
        threading.Thread(
            target=read_stream,
            args=(process.stdout, stdout, MAX_STDOUT),
            daemon=True
        ),
        threading.Thread(
            target=read_stream,
            args=(process.stderr, stderr, MAX_STDERR),
            daemon=True
        ),
        threading.Thread(
            target=write_input,
            daemon=True
        )
    ]

    deadline = time.monotonic() + timeout

    try:

        for thread in threads:
            thread.start()

        while True:

            if exceeded.is_set():

                raise WorkerOutputError(
                    "Worker output limit exceeded."
                )

            if failed.is_set():

                raise WorkerOutputError(
                    "Worker communication failed."
                )

            if (
                process.poll() is not None
                and not any(t.is_alive() for t in threads)
            ):
                break

            if time.monotonic() >= deadline:

                raise subprocess.TimeoutExpired(
                    command, timeout
                )

            time.sleep(0.05)

        if exceeded.is_set():

            raise WorkerOutputError(
                "Worker output limit exceeded."
            )

        if failed.is_set():

            raise WorkerOutputError(
                "Worker communication failed."
            )

        return subprocess.CompletedProcess(
            command,
            process.returncode,
            stdout.decode(encoding),
            stderr.decode(encoding, errors="replace")
        )

    finally:

        if process.poll() is None:

            process.kill()

        process.wait(timeout=5)

        for thread in threads:
            thread.join(timeout=1)

        for stream in (
            process.stdin,
            process.stdout,
            process.stderr
        ):
            if not stream.closed:
                stream.close()
