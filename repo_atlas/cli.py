"""CLI interface for repo-atlas."""

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .analyzer import analyze_codebase
from .layout import compute_layout
from .renderer import render_city

console = Console()


@click.command()
@click.argument("directory", default=".")
@click.option("--output", "-o", default="city.html", help="Output HTML file path")
@click.option("--name", "-n", default=None, help="Project name (default: directory name)")
@click.option("--verbose", "-v", is_flag=True, help="Show detailed file metrics")
@click.option("--top", "-t", type=int, default=20, help="Show top N files by complexity")
def main(directory, output, name, verbose, top):
    """Generate a 3D city visualization of a codebase.

    DIRECTORY is the root of the codebase to visualize (default: current directory).

    Examples:

        repo-atlas ./my-project -o my-city.html

        repo-atlas . --name "My Project" -v

        repo-atlas ~/code/big-repo -o viz.html --top 30
    """
    root = Path(directory).resolve()
    if not root.exists():
        console.print(f"[red]Error: Directory '{directory}' does not exist[/red]")
        sys.exit(1)

    project_name = name or root.name
    output_path = Path(output).resolve()

    console.print(Panel(
        f"[bold]{project_name}[/bold]\n"
        f"Root: [dim]{root}[/dim]\n"
        f"Output: [dim]{output_path}[/dim]",
        title="[bold blue]repo-atlas[/bold blue]",
        border_style="blue",
    ))

    # Analyze
    with console.status("[bold green]Analyzing codebase..."):
        files, directories = analyze_codebase(root)

    if not files:
        console.print("[yellow]No source files found in the directory.[/yellow]")
        sys.exit(0)

    total_loc = sum(f.loc for f in files)
    avg_complexity = sum(f.complexity for f in files) / len(files)

    console.print(f"\n  Files:       [bold]{len(files)}[/bold]")
    console.print(f"  Directories: [bold]{len(directories)}[/bold]")
    console.print(f"  Total LOC:   [bold]{total_loc:,}[/bold]")
    console.print(f"  Avg complexity: [bold]{avg_complexity:.1f}[/bold]")

    # Show top complex files
    if verbose or top:
        sorted_files = sorted(files, key=lambda f: f.complexity, reverse=True)[:top]

        table = Table(title=f"\nTop {min(top, len(sorted_files))} Files by Complexity")
        table.add_column("File", style="cyan")
        table.add_column("LOC", justify="right", style="green")
        table.add_column("Complexity", justify="right", style="yellow")
        table.add_column("Imports", justify="right")
        table.add_column("Contributor", style="dim")

        for f in sorted_files:
            cx_color = "green" if f.complexity_normalized < 0.3 else "yellow" if f.complexity_normalized < 0.6 else "red"
            table.add_row(
                f.path,
                str(f.loc),
                f"[{cx_color}]{f.complexity}[/{cx_color}]",
                str(f.import_count),
                f.top_contributor or "-",
            )
        console.print(table)

    # Layout
    with console.status("[bold green]Computing city layout..."):
        buildings, neighborhoods = compute_layout(files, directories)

    # Render
    with console.status("[bold green]Rendering 3D city..."):
        render_city(buildings, neighborhoods, project_name, output_path)

    console.print(f"\n[bold green]City generated![/bold green] Open in browser:")
    console.print(f"  [cyan]file://{output_path}[/cyan]\n")


if __name__ == "__main__":
    main()
