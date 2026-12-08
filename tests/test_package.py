import app
import app.assistant
import app.shared


def test_packages_import():
    assert app.__doc__ and app.shared.__doc__ and app.assistant.__doc__
