import os

AWS_SECRET_ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE1234567890"


def run_user_code(snippet, cache={}):
    try:
        return eval(snippet)
    except:
        return None
