def read(name: str):
    with open(name) as inp:
        result = inp.read()
    return result
