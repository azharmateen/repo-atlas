"""City layout algorithm - positions files as buildings in a city grid."""

import math
from dataclasses import dataclass, field
from typing import Any

from .analyzer import FileMetrics, DirectoryInfo


@dataclass
class Building:
    """A building in the city (represents a file)."""

    file: FileMetrics
    x: float = 0.0
    y: float = 0.0  # Height (vertical axis in 3D)
    z: float = 0.0
    width: float = 1.0
    height: float = 1.0  # Building height (based on LOC)
    depth: float = 1.0
    color: str = "#00ff00"  # Green to red based on complexity
    neighborhood: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.file.path,
            "filename": self.file.filename,
            "directory": self.file.directory,
            "x": round(self.x, 2),
            "y": round(self.height / 2, 2),  # Center Y
            "z": round(self.z, 2),
            "width": round(self.width, 2),
            "height": round(self.height, 2),
            "depth": round(self.depth, 2),
            "color": self.color,
            "loc": self.file.loc,
            "complexity": self.file.complexity,
            "complexity_norm": round(self.file.complexity_normalized, 3),
            "imports": self.file.import_count,
            "top_contributor": self.file.top_contributor,
            "last_modified": self.file.last_modified,
            "extension": self.file.extension,
            "total_lines": self.file.total_lines,
        }


@dataclass
class Neighborhood:
    """A neighborhood in the city (represents a directory)."""

    name: str
    x: float = 0.0
    z: float = 0.0
    width: float = 10.0
    depth: float = 10.0
    file_count: int = 0
    color: str = "#333333"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "x": round(self.x, 2),
            "z": round(self.z, 2),
            "width": round(self.width, 2),
            "depth": round(self.depth, 2),
            "file_count": self.file_count,
            "color": self.color,
        }


def compute_layout(files: list[FileMetrics], directories: list[DirectoryInfo]) -> tuple[list[Building], list[Neighborhood]]:
    """Compute the city layout from analyzed files.

    Layout strategy:
    - Group files by directory (neighborhood)
    - Each neighborhood is a rectangular area on the ground
    - Files within a neighborhood are laid out in a grid
    - Building height = LOC (scaled)
    - Building color = complexity (green to yellow to red)
    - Building width/depth = constant (with slight variation by import count)
    """
    if not files:
        return [], []

    # Group files by directory
    dir_groups: dict[str, list[FileMetrics]] = {}
    for f in files:
        d = f.directory
        if d not in dir_groups:
            dir_groups[d] = []
        dir_groups[d].append(f)

    # Sort directories by total LOC (biggest neighborhoods first)
    sorted_dirs = sorted(dir_groups.items(), key=lambda x: sum(f.loc for f in x[1]), reverse=True)

    # Compute max LOC for height scaling
    max_loc = max((f.loc for f in files), default=1)
    if max_loc == 0:
        max_loc = 1

    buildings: list[Building] = []
    neighborhoods: list[Neighborhood] = []

    # Layout neighborhoods in a spiral pattern
    spacing = 3.0  # Space between neighborhoods
    building_size = 1.5  # Base building footprint
    building_gap = 0.5  # Gap between buildings
    max_height = 30.0  # Maximum building height

    # Use a simple grid layout for neighborhoods
    num_dirs = len(sorted_dirs)
    grid_cols = max(1, math.ceil(math.sqrt(num_dirs)))

    neighborhood_x = 0.0
    neighborhood_z = 0.0
    max_row_depth = 0.0

    for idx, (dir_name, dir_files) in enumerate(sorted_dirs):
        # Sort files within directory by LOC (tallest buildings in center)
        dir_files.sort(key=lambda f: f.loc, reverse=True)

        # Calculate grid for this neighborhood
        n_files = len(dir_files)
        cols = max(1, math.ceil(math.sqrt(n_files)))
        rows = math.ceil(n_files / cols)

        # Neighborhood dimensions
        nh_width = cols * (building_size + building_gap) + building_gap
        nh_depth = rows * (building_size + building_gap) + building_gap

        # Create neighborhood
        nh_color = _neighborhood_color(idx)
        neighborhood = Neighborhood(
            name=dir_name,
            x=neighborhood_x + nh_width / 2,
            z=neighborhood_z + nh_depth / 2,
            width=nh_width,
            depth=nh_depth,
            file_count=n_files,
            color=nh_color,
        )
        neighborhoods.append(neighborhood)

        # Place buildings within the neighborhood
        for i, file in enumerate(dir_files):
            col = i % cols
            row = i // cols

            # Building position (relative to neighborhood origin)
            bx = neighborhood_x + building_gap + col * (building_size + building_gap) + building_size / 2
            bz = neighborhood_z + building_gap + row * (building_size + building_gap) + building_size / 2

            # Building height from LOC
            height = max(0.5, (file.loc / max_loc) * max_height)

            # Building width slightly varies by import count
            width = building_size * (0.8 + min(0.4, file.import_count * 0.02))
            depth = building_size * (0.8 + min(0.4, file.import_count * 0.02))

            # Color from complexity
            color = _complexity_color(file.complexity_normalized)

            building = Building(
                file=file,
                x=bx,
                z=bz,
                width=width,
                height=height,
                depth=depth,
                color=color,
                neighborhood=dir_name,
            )
            buildings.append(building)

        # Move to next neighborhood position
        max_row_depth = max(max_row_depth, nh_depth)

        if (idx + 1) % grid_cols == 0:
            # New row
            neighborhood_x = 0.0
            neighborhood_z += max_row_depth + spacing
            max_row_depth = 0.0
        else:
            neighborhood_x += nh_width + spacing

    return buildings, neighborhoods


def _complexity_color(normalized: float) -> str:
    """Map complexity (0-1) to a color gradient: green -> yellow -> red."""
    # HSL approach: 120 (green) -> 60 (yellow) -> 0 (red)
    if normalized <= 0.5:
        # Green to yellow
        r = int(255 * (normalized * 2))
        g = 255
    else:
        # Yellow to red
        r = 255
        g = int(255 * (1 - (normalized - 0.5) * 2))

    b = 20  # Slight blue for depth
    return f"#{r:02x}{g:02x}{b:02x}"


def _neighborhood_color(index: int) -> str:
    """Generate a subtle ground color for each neighborhood."""
    colors = [
        "#1a2a1a", "#1a1a2a", "#2a1a1a", "#1a2a2a",
        "#2a2a1a", "#2a1a2a", "#1a1a1a", "#2a2a2a",
        "#1d2d1d", "#1d1d2d", "#2d1d1d", "#1d2d2d",
    ]
    return colors[index % len(colors)]
