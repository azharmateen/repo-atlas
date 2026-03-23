"""Render the city as a self-contained HTML file with Three.js."""

import json
from pathlib import Path

from .layout import Building, Neighborhood


TEMPLATE_DIR = Path(__file__).parent / "templates"


def render_city(buildings: list[Building], neighborhoods: list[Neighborhood],
                project_name: str, output_path: Path):
    """Generate a self-contained HTML file with the 3D city visualization."""

    buildings_json = json.dumps([b.to_dict() for b in buildings])
    neighborhoods_json = json.dumps([n.to_dict() for n in neighborhoods])

    # Calculate camera position based on city size
    if buildings:
        max_x = max(b.x for b in buildings)
        max_z = max(b.z for b in buildings)
        max_h = max(b.height for b in buildings)
        cam_distance = max(max_x, max_z, 30) * 1.2
        cam_height = max_h * 1.5
    else:
        cam_distance = 50
        cam_height = 30

    total_files = len(buildings)
    total_loc = sum(b.file.loc for b in buildings)
    total_dirs = len(neighborhoods)

    html = _generate_html(
        buildings_json=buildings_json,
        neighborhoods_json=neighborhoods_json,
        project_name=project_name,
        cam_distance=cam_distance,
        cam_height=cam_height,
        total_files=total_files,
        total_loc=total_loc,
        total_dirs=total_dirs,
    )

    output_path.write_text(html)


def _generate_html(buildings_json: str, neighborhoods_json: str,
                   project_name: str, cam_distance: float, cam_height: float,
                   total_files: int, total_loc: int, total_dirs: int) -> str:
    """Generate the full HTML page."""

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{project_name} - repo-atlas</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ overflow: hidden; background: #0a0a1a; font-family: 'SF Mono', 'Cascadia Code', monospace; }}
#info {{
    position: absolute; top: 15px; left: 15px; z-index: 100;
    background: rgba(10, 10, 26, 0.9); border: 1px solid #333; border-radius: 8px;
    padding: 12px 16px; color: #ccc; font-size: 13px; max-width: 300px;
    backdrop-filter: blur(10px);
}}
#info h2 {{ color: #667eea; margin-bottom: 6px; font-size: 16px; }}
#info .stat {{ color: #888; font-size: 11px; }}
#tooltip {{
    position: absolute; display: none; z-index: 200;
    background: rgba(10, 10, 26, 0.95); border: 1px solid #667eea; border-radius: 8px;
    padding: 12px 16px; color: #e0e0e0; font-size: 12px; pointer-events: none;
    max-width: 350px; backdrop-filter: blur(10px);
}}
#tooltip h3 {{ color: #667eea; margin-bottom: 6px; font-size: 14px; word-break: break-all; }}
#tooltip .metric {{ margin: 2px 0; }}
#tooltip .metric span {{ color: #888; }}
#tooltip .bar {{ display: inline-block; height: 8px; border-radius: 2px; margin-left: 4px; vertical-align: middle; }}
#search {{
    position: absolute; top: 15px; right: 15px; z-index: 100;
    background: rgba(10, 10, 26, 0.9); border: 1px solid #333; border-radius: 8px;
    padding: 8px 12px; backdrop-filter: blur(10px);
}}
#search input {{
    background: transparent; border: none; color: white; font-family: inherit;
    font-size: 13px; outline: none; width: 200px;
}}
#search input::placeholder {{ color: #555; }}
#legend {{
    position: absolute; bottom: 15px; left: 15px; z-index: 100;
    background: rgba(10, 10, 26, 0.9); border: 1px solid #333; border-radius: 8px;
    padding: 10px 14px; color: #888; font-size: 11px;
    backdrop-filter: blur(10px);
}}
#legend h4 {{ color: #ccc; margin-bottom: 6px; }}
.legend-row {{ display: flex; align-items: center; margin: 3px 0; }}
.legend-box {{ width: 20px; height: 10px; border-radius: 2px; margin-right: 8px; }}
#controls {{
    position: absolute; bottom: 15px; right: 15px; z-index: 100;
    color: #555; font-size: 11px; text-align: right;
}}
</style>
</head>
<body>

<div id="info">
    <h2>{project_name}</h2>
    <div class="stat">{total_files} files | {total_loc:,} LOC | {total_dirs} directories</div>
    <div class="stat" style="margin-top:4px;color:#555">Click buildings to inspect. Scroll to zoom.</div>
</div>

<div id="search">
    <input type="text" id="searchInput" placeholder="Search files..." oninput="searchFiles(this.value)">
</div>

<div id="tooltip"></div>

<div id="legend">
    <h4>Complexity</h4>
    <div class="legend-row"><div class="legend-box" style="background:#00ff14"></div> Low</div>
    <div class="legend-row"><div class="legend-box" style="background:#ffff14"></div> Medium</div>
    <div class="legend-row"><div class="legend-box" style="background:#ff0014"></div> High</div>
    <h4 style="margin-top:8px">Height = Lines of Code</h4>
</div>

<div id="controls">
    Drag: orbit | Scroll: zoom | Click: inspect
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
// Inline OrbitControls (minimal implementation)
THREE.OrbitControls = function(camera, domElement) {{
    this.camera = camera;
    this.domElement = domElement;
    this.target = new THREE.Vector3();
    this.enableDamping = true;
    this.dampingFactor = 0.05;

    var scope = this;
    var spherical = new THREE.Spherical();
    var sphericalDelta = new THREE.Spherical();
    var scale = 1;
    var panOffset = new THREE.Vector3();
    var rotateStart = new THREE.Vector2();
    var rotateEnd = new THREE.Vector2();
    var rotateDelta = new THREE.Vector2();
    var panStart = new THREE.Vector2();
    var panEnd = new THREE.Vector2();
    var panDelta = new THREE.Vector2();
    var state = 0; // 0=none, 1=rotate, 2=pan

    var offset = new THREE.Vector3();
    offset.copy(camera.position).sub(scope.target);
    spherical.setFromVector3(offset);

    function onMouseDown(event) {{
        if (event.button === 0) {{ state = 1; rotateStart.set(event.clientX, event.clientY); }}
        else if (event.button === 2) {{ state = 2; panStart.set(event.clientX, event.clientY); }}
        document.addEventListener('mousemove', onMouseMove, false);
        document.addEventListener('mouseup', onMouseUp, false);
    }}
    function onMouseMove(event) {{
        if (state === 1) {{
            rotateEnd.set(event.clientX, event.clientY);
            rotateDelta.subVectors(rotateEnd, rotateStart);
            sphericalDelta.theta -= 2 * Math.PI * rotateDelta.x / domElement.clientHeight;
            sphericalDelta.phi -= 2 * Math.PI * rotateDelta.y / domElement.clientHeight;
            rotateStart.copy(rotateEnd);
        }} else if (state === 2) {{
            panEnd.set(event.clientX, event.clientY);
            panDelta.subVectors(panEnd, panStart);
            var te = camera.matrix.elements;
            var v = new THREE.Vector3(te[0], te[1], te[2]).multiplyScalar(-panDelta.x * 0.05);
            var v2 = new THREE.Vector3(te[4], te[5], te[6]).multiplyScalar(panDelta.y * 0.05);
            panOffset.add(v).add(v2);
            panStart.copy(panEnd);
        }}
    }}
    function onMouseUp() {{
        state = 0;
        document.removeEventListener('mousemove', onMouseMove, false);
        document.removeEventListener('mouseup', onMouseUp, false);
    }}
    function onWheel(event) {{
        if (event.deltaY > 0) scale *= 1.1;
        else scale *= 0.9;
    }}

    domElement.addEventListener('mousedown', onMouseDown, false);
    domElement.addEventListener('wheel', onWheel, false);
    domElement.addEventListener('contextmenu', function(e) {{ e.preventDefault(); }}, false);

    this.update = function() {{
        offset.copy(camera.position).sub(scope.target);
        spherical.setFromVector3(offset);
        spherical.theta += sphericalDelta.theta * (scope.enableDamping ? scope.dampingFactor : 1);
        spherical.phi += sphericalDelta.phi * (scope.enableDamping ? scope.dampingFactor : 1);
        spherical.phi = Math.max(0.05, Math.min(Math.PI / 2 - 0.05, spherical.phi));
        spherical.radius *= scale;
        spherical.radius = Math.max(5, Math.min(500, spherical.radius));
        scale = 1;
        scope.target.add(panOffset);
        offset.setFromSpherical(spherical);
        camera.position.copy(scope.target).add(offset);
        camera.lookAt(scope.target);
        sphericalDelta.theta *= (1 - scope.dampingFactor);
        sphericalDelta.phi *= (1 - scope.dampingFactor);
        panOffset.multiplyScalar(1 - scope.dampingFactor);
    }};
}};

// Data
const buildings = {buildings_json};
const neighborhoods = {neighborhoods_json};

// Scene setup
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0a0a1a);
scene.fog = new THREE.FogExp2(0x0a0a1a, 0.003);

const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 1000);
camera.position.set({cam_distance}, {cam_height}, {cam_distance});

const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(window.devicePixelRatio);
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

const controls = new THREE.OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

// Lights
const ambient = new THREE.AmbientLight(0x404060, 0.6);
scene.add(ambient);
const directional = new THREE.DirectionalLight(0xffffff, 0.8);
directional.position.set(50, 80, 50);
directional.castShadow = true;
scene.add(directional);
const point = new THREE.PointLight(0x667eea, 0.5, 200);
point.position.set(0, 50, 0);
scene.add(point);

// Ground plane
const groundSize = Math.max(...buildings.map(b => Math.max(b.x, b.z)), 50) * 2 + 40;
const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(groundSize, groundSize),
    new THREE.MeshLambertMaterial({{ color: 0x111122 }})
);
ground.rotation.x = -Math.PI / 2;
ground.position.y = -0.1;
ground.receiveShadow = true;
scene.add(ground);

// Grid helper
const grid = new THREE.GridHelper(groundSize, Math.floor(groundSize / 5), 0x222244, 0x181830);
scene.add(grid);

// Neighborhood platforms
neighborhoods.forEach(n => {{
    const geo = new THREE.BoxGeometry(n.width, 0.2, n.depth);
    const mat = new THREE.MeshLambertMaterial({{ color: n.color }});
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(n.x, 0, n.z);
    mesh.receiveShadow = true;
    scene.add(mesh);
}});

// Buildings
const buildingMeshes = [];
const raycaster = new THREE.Raycaster();
const mouse = new THREE.Vector2();

buildings.forEach((b, i) => {{
    const geo = new THREE.BoxGeometry(b.width, b.height, b.depth);
    const mat = new THREE.MeshPhongMaterial({{
        color: b.color,
        emissive: b.color,
        emissiveIntensity: 0.15,
        shininess: 30,
    }});
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(b.x, b.height / 2, b.z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.userData = {{ index: i, data: b }};
    scene.add(mesh);
    buildingMeshes.push(mesh);
}});

// Center camera target
if (buildings.length > 0) {{
    const cx = buildings.reduce((s, b) => s + b.x, 0) / buildings.length;
    const cz = buildings.reduce((s, b) => s + b.z, 0) / buildings.length;
    controls.target.set(cx, 0, cz);
    camera.lookAt(cx, 0, cz);
}}

// Tooltip
const tooltip = document.getElementById('tooltip');
let highlighted = null;
let originalColor = null;

renderer.domElement.addEventListener('mousemove', (event) => {{
    mouse.x = (event.clientX / window.innerWidth) * 2 - 1;
    mouse.y = -(event.clientY / window.innerHeight) * 2 + 1;
    raycaster.setFromCamera(mouse, camera);
    const intersects = raycaster.intersectObjects(buildingMeshes);

    if (intersects.length > 0) {{
        const obj = intersects[0].object;
        const b = obj.userData.data;

        if (highlighted && highlighted !== obj) {{
            highlighted.material.emissiveIntensity = 0.15;
            if (originalColor) highlighted.material.emissive.set(originalColor);
        }}
        highlighted = obj;
        originalColor = b.color;
        obj.material.emissiveIntensity = 0.5;
        obj.material.emissive.set(0x667eea);

        tooltip.style.display = 'block';
        tooltip.style.left = (event.clientX + 15) + 'px';
        tooltip.style.top = (event.clientY + 15) + 'px';

        const cxBar = Math.round(b.complexity_norm * 100);
        const cxColor = b.color;

        tooltip.innerHTML = `
            <h3>${{b.path}}</h3>
            <div class="metric"><span>LOC:</span> ${{b.loc}} (${{b.total_lines}} total)</div>
            <div class="metric"><span>Complexity:</span> ${{b.complexity}} <div class="bar" style="width:${{cxBar}}px;background:${{cxColor}}"></div></div>
            <div class="metric"><span>Imports:</span> ${{b.imports}}</div>
            <div class="metric"><span>Type:</span> ${{b.extension}}</div>
            ${{b.top_contributor ? '<div class="metric"><span>Last author:</span> ' + b.top_contributor + '</div>' : ''}}
            ${{b.last_modified ? '<div class="metric"><span>Modified:</span> ' + b.last_modified + '</div>' : ''}}
            <div class="metric"><span>Directory:</span> ${{b.directory}}</div>
        `;
    }} else {{
        if (highlighted) {{
            highlighted.material.emissiveIntensity = 0.15;
            if (originalColor) highlighted.material.emissive.set(originalColor);
            highlighted = null;
        }}
        tooltip.style.display = 'none';
    }}
}});

// Click to focus
renderer.domElement.addEventListener('click', (event) => {{
    raycaster.setFromCamera(mouse, camera);
    const intersects = raycaster.intersectObjects(buildingMeshes);
    if (intersects.length > 0) {{
        const obj = intersects[0].object;
        const pos = obj.position;
        // Animate camera to focus on building
        controls.target.set(pos.x, pos.y, pos.z);
    }}
}});

// Search
function searchFiles(query) {{
    const q = query.toLowerCase();
    buildingMeshes.forEach(mesh => {{
        const b = mesh.userData.data;
        if (q && !b.path.toLowerCase().includes(q)) {{
            mesh.material.opacity = 0.1;
            mesh.material.transparent = true;
        }} else {{
            mesh.material.opacity = 1;
            mesh.material.transparent = false;
        }}
    }});
}}

// Resize
window.addEventListener('resize', () => {{
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
}});

// Animate
function animate() {{
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
}}
animate();
</script>
</body>
</html>'''
