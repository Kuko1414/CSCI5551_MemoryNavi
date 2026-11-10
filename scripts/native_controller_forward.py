"""Forward Webots controller bytes over Docker exec's binary stdin/stdout."""
import socket
import select
import subprocess
import sys
import threading
import zlib


def forward(connection, pipe_in, pipe_out, initial_data=b'', initial_socket_data=b''):
    """Losslessly compress the byte stream; flush each available socket chunk."""
    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def from_pipe():
        decoder = zlib.decompressobj()
        connection.sendall(decoder.decompress(initial_data))
        while data := pipe_in.read1(1024 * 1024):
            connection.sendall(decoder.decompress(data))
        connection.shutdown(socket.SHUT_WR)

    sender = threading.Thread(target=from_pipe)
    encoder = zlib.compressobj(level=1)
    pipe_out.write(encoder.compress(initial_socket_data) + encoder.flush(zlib.Z_SYNC_FLUSH))
    pipe_out.flush()
    sender.start()
    while data := connection.recv(1024 * 1024):
        pipe_out.write(encoder.compress(data) + encoder.flush(zlib.Z_SYNC_FLUSH))
        pipe_out.flush()
    pipe_out.close()
    sender.join()


if sys.argv[1] == '--listen':
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', 1235))
        listener.listen()
        # webots-controller first opens and closes a port discovery connection.
        probes = [listener]
        initial_socket_data = b''
        while not initial_socket_data:
            readable, _, _ = select.select(probes, [], [])
            for probe in readable:
                if probe is listener:
                    connection, _ = listener.accept()
                    probes.append(connection)
                else:
                    initial_socket_data = probe.recv(1024 * 1024)
                    if initial_socket_data:
                        connection = probe
                        break
                    probes.remove(probe)
                    probe.close()
        for probe in probes:
            if probe is not listener and probe is not connection:
                probe.close()
        with connection:
            forward(connection, sys.stdin.buffer, sys.stdout.buffer,
                    initial_socket_data=initial_socket_data)
else:
    container = sys.argv[1]
    relay = subprocess.Popen(
        ['docker', 'exec', '-i', container, 'python3',
         '/usr/local/bin/forward-controller.py', '--listen'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )
    # Wait for the controller hello before opening Webots' native TCP socket.
    initial_data = relay.stdout.read1(1024 * 1024)
    with socket.create_connection(('127.0.0.1', 1235)) as webots:
        forward(webots, relay.stdout, relay.stdin, initial_data)
    relay.wait()
