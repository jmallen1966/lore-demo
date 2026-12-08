import os

os.environ["LORE_ASSISTANT_PROVIDER"] = "fake"   # the service under test never calls a real model
