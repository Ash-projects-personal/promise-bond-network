import test_core

tests = [v for k, v in sorted(vars(test_core).items()) if k.startswith("test_")]
for test in tests:
    test()
    print("PASS", test.__name__)
print(f"{len(tests)} tests passed")
