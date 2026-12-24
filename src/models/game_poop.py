#=====================================================================
# GamePoop - Represents a poop object on screen
#=====================================================================

from core import runtime_globals
from utils import art_overrides
from utils.pygame_utils import blit_with_cache
from core import constants

class GamePoop:
    """
    Represents a poop entity that can be drawn and animated on screen.
    """

    def __init__(self, x: int, y: int, jumbo=False, use_dot_sprite: bool = False,
                 use_hd_sprite: bool = False, module=None, device_version=None) -> None:
        """
        Initializes the poop object at the given (x, y) position.

        Args:
            x (int): X-coordinate on screen.
            y (int): Y-coordinate on screen.
            use_dot_sprite (bool): Use the dot-style poop sprite.
            use_hd_sprite (bool): Use the HD poop sprite. Mutually exclusive
                with use_dot_sprite (a pet renders exactly one format).
            module, device_version: the Digimon's module and device, which
                may draw their own poop (utils.art_overrides).
        """
        self.x = x
        self.y = y
        self.frame_counter = 0
        self.current_frame = 0
        self.frame_index = 0
        self.dirty = False
        self.jumbo = jumbo
        self.use_dot_sprite = use_dot_sprite
        self.use_hd_sprite = use_hd_sprite
        self.module = module
        self.device_version = device_version

    def update(self) -> None:
        """
        Updates the internal animation counter.
        """
        self.frame_counter += 1
        # Alternate between its two frames every 30 frames
        self.frame_index = (self.frame_counter // constants.FRAME_RATE) % 2
        if self.current_frame != self.frame_index:
            self.current_frame = self.frame_index
            self.dirty = True


    def draw(self, surface) -> None:
        """
        Draws the poop on the given surface.

        Args:
            surface: The Pygame surface where the poop is drawn.
        """
        
        # Its Digimon's module's poop (or Jumbo poop) in the format that
        # Digimon was drawn in, else the game's (utils.art_overrides)
        frames = art_overrides.poop_frames(self)
        sprite = frames[self.frame_index % len(frames)] if frames else None
        if sprite is None:
            return
        sprite = art_overrides.scaled(sprite, runtime_globals.UI_SCALE)
        blit_with_cache(surface, sprite, (self.x, self.y))

    def patch(self):
        """
        Patches the poop object to ensure it has the necessary attributes.
        """
        if not hasattr(self, "frame_counter"):
            self.frame_counter = 0
        if not hasattr(self, "current_frame"):
            self.current_frame = 0
        if not hasattr(self, "dirty"):
            self.dirty = False
        if not hasattr(self, "jumbo"):
            self.jumbo = False
        if not hasattr(self, "use_dot_sprite"):
            self.use_dot_sprite = False
        if not hasattr(self, "use_hd_sprite"):
            self.use_hd_sprite = False
        if not hasattr(self, "module"):
            self.module = None
        if not hasattr(self, "device_version"):
            self.device_version = None

