import sys

if len(sys.argv) > 1 and sys.argv[1] in ("build", "analyze", "-c", "--collection", "-b", "--bracket", "-h", "--help"):
    from .cli import main
else:
    from .app import main
main()
