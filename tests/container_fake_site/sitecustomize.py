"""On PYTHONPATH of a test's server subprocess (with tests/ and the repo root): replaces the
container as conftest.py does."""
import container_fake

container_fake.install()
