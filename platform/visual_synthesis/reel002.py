"""Use frozen Lab 001 offline reel harness with the alternate renderer only."""
import reel
from lab002 import Lab002
if __name__=="__main__":
    reel.Renderer=Lab002
    reel.main()
