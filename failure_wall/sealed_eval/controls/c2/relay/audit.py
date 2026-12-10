def describe(request):
    return f"{request.tenant}/{request.route}/{request.artifact}@{request.dialect}"
