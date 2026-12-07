import subprocess


def wc(file_name):
    rv = subprocess.run(['wc', file_name], capture_output=True)
    op = rv.stdout.decode('utf-8')
    if len(op) == 0:
        return 0
    items = op.split()
    return int(items[1])