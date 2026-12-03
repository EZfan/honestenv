from dataclasses import replace

from honestenv.plugins import Case


def setup(root):
    return None


def cases(package):
    return [Case('my-check', 'plugin', 'unknown', 'plugin: example', setup)]


def raising(package):
    raise KeyError('example')


def malformed_details(package):
    return [replace(cases(package)[0], details=5)]


def missing_name(package):
    case = cases(package)[0]
    object.__delattr__(case, 'name')
    return [case]


def collision(package):
    return [replace(cases(package)[0], name='nop')]


def static_collision(package):
    return [replace(cases(package)[0], name='static:' + name)
            for name in ('schema', 'lint', 'baseline')]


def setup_failure(root):
    raise RuntimeError('setup failed')


def failing_setup(package):
    return [replace(cases(package)[0], setup=setup_failure)]
