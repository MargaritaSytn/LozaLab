"""Planning of field rounds: haversine distance, nearest neighbour, 2-opt (BL-7)."""

import pytest

from app.services.route_planner import (
    EARTH_RADIUS_KM,
    Stop,
    haversine_km,
    nearest_neighbour,
    path_length,
    plan_route,
    two_opt,
)

STEP = 0.01  # degrees of longitude between neighbouring test plots
BASE_LAT, BASE_LON = 46.13, 30.38


def point(index: int) -> tuple[float, float]:
    return 0.0, index * STEP


def test_haversine_distance():
    one_degree = 2 * 3.141592653589793 * EARTH_RADIUS_KM / 360  # ≈ 111.2 km along a meridian
    assert haversine_km((46.0, 30.0), (47.0, 30.0)) == pytest.approx(one_degree)
    assert haversine_km((46.0, 30.0), (46.0, 30.0)) == 0
    # A degree of longitude is shorter in the south of Ukraine than at the equator.
    assert haversine_km((46.0, 30.0), (46.0, 31.0)) < haversine_km((0.0, 30.0), (0.0, 31.0))


def test_nearest_neighbour_and_two_opt():
    points = [point(3), point(1), point(2)]
    assert nearest_neighbour(points, start=point(0)) == [1, 2, 0]
    crossed = [point(0), point(2), point(1), point(3)]
    assert two_opt(crossed) == [point(0), point(1), point(2), point(3)]
    assert path_length(two_opt(crossed)) < path_length(crossed)


def test_critical_stops_come_first_even_if_far():
    stops = [
        Stop(task_id=1, point=point(1), critical=False),
        Stop(task_id=2, point=point(5), critical=True),
        Stop(task_id=3, point=point(2), critical=False),
    ]
    ordered = plan_route(stops, start=point(0))
    assert [stop.task_id for stop in ordered] == [2, 3, 1]


def test_without_start_the_most_urgent_stop_is_first():
    stops = [Stop(task_id=n, point=point(p), critical=False) for n, p in [(7, 2), (8, 0), (9, 1)]]
    assert [stop.task_id for stop in plan_route(stops)] == [7, 9, 8]


def test_tasks_of_one_plot_are_visited_together():
    stops = [
        Stop(task_id=1, point=point(1), critical=False),
        Stop(task_id=2, point=point(3), critical=False),
        Stop(task_id=3, point=point(1), critical=False),
    ]
    assert [stop.task_id for stop in plan_route(stops, start=point(0))] == [1, 3, 2]


def square(index: int) -> dict:
    """A small plot contour; plots lie on one parallel, 0.01° of longitude apart."""
    lon = BASE_LON + index * STEP
    size = 0.001
    ring = [
        [lon, BASE_LAT],
        [lon + size, BASE_LAT],
        [lon + size, BASE_LAT + size],
        [lon, BASE_LAT + size],
        [lon, BASE_LAT],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


@pytest.fixture
def round_of_three(client, owner, farm) -> dict:
    """A route whose stops were entered in a zigzag order: plot 3, plot 1, plot 2, no-map plot."""
    task_ids = {}
    for index in (1, 2, 3, 0):
        plot = {"code": f"P-{index}", "name": f"Ділянка {index}"}
        if index:
            plot["contour"] = square(index)
        created = client.post(f"/api/v1/farms/{farm['id']}/plots", json=plot, headers=owner)
        task = {"plot_id": created.json()["id"], "title": f"Огляд {index}"}
        if index == 3:
            task["priority_level"] = "critical"
        response = client.post(
            f"/api/v1/farms/{farm['id']}/inspection-tasks", json=task, headers=owner
        )
        task_ids[index] = response.json()["id"]
    body = {
        "name": "Ранковий обхід",
        "planned_date": "2026-07-01",
        "task_ids": [task_ids[3], task_ids[0], task_ids[1], task_ids[2]],
    }
    route = client.post(f"/api/v1/farms/{farm['id']}/routes", json=body, headers=owner).json()
    return {"route": route, "tasks": task_ids}


def test_optimize_route_through_api(client, owner, round_of_three):
    route, tasks = round_of_three["route"], round_of_three["tasks"]
    start = {"start_latitude": BASE_LAT, "start_longitude": BASE_LON}
    response = client.post(f"/api/v1/routes/{route['id']}:optimize", json=start, headers=owner)
    assert response.status_code == 200, response.text
    body = response.json()
    stops = [stop["task_id"] for stop in body["route"]["stops"]]
    # The critical plot 3 goes first despite the distance; the plot without a map goes last.
    assert stops == [tasks[3], tasks[2], tasks[1], tasks[0]]
    assert body["unplaced_task_ids"] == [tasks[0]]
    # To the centre of plot 3 (0.0305° east, 0.0005° north), then 0.01° and 0.01° back west;
    # a degree of longitude at 46.13° N is about 77 km.
    assert body["distance_km"] == pytest.approx(3.89, abs=0.01)


def test_only_planned_route_can_be_optimized(client, owner, round_of_three):
    route = round_of_three["route"]
    client.patch(f"/api/v1/routes/{route['id']}", json={"status": "completed"}, headers=owner)
    response = client.post(
        f"/api/v1/routes/{route['id']}:optimize",
        headers={**owner, "Accept-Language": "en"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Only a planned route can be reordered"


def test_inspector_cannot_reorder_route(api, client, owner, farm, round_of_three):
    api.add_member(owner, farm["id"], api.register("inspector@vineyard.ua")["email"], "inspector")
    inspector = api.login("inspector@vineyard.ua")
    response = client.post(
        f"/api/v1/routes/{round_of_three['route']['id']}:optimize", headers=inspector
    )
    assert response.status_code == 403
