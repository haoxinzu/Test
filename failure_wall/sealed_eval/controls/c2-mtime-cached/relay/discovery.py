def candidates(directory):
    return sorted(path for path in directory.glob("*.py")
                  if not path.name.startswith("_") and path.is_file())
