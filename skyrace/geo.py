"""Great-circle helpers. Distances in nautical miles, angles in degrees."""
from math import asin, atan2, cos, degrees, radians, sin, sqrt

EARTH_NM = 3440.065
NM_TO_MI = 1.15078


def distance_nm(lat1, lon1, lat2, lon2):
    p1, p2 = radians(lat1), radians(lat2)
    h = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return EARTH_NM * 2 * asin(min(1.0, sqrt(h)))


def bearing(lat1, lon1, lat2, lon2):
    a1, b1, a2, b2 = map(radians, (lat1, lon1, lat2, lon2))
    y = sin(b2 - b1) * cos(a2)
    x = cos(a1) * sin(a2) - sin(a1) * cos(a2) * cos(b2 - b1)
    return (degrees(atan2(y, x)) + 360) % 360


def angle_diff(a, b):
    """Smallest absolute difference between two headings."""
    return abs((a - b + 180) % 360 - 180)


def cross_track_nm(lat, lon, lat1, lon1, lat2, lon2):
    """Distance from a point to the great circle through two others (always positive)."""
    d13 = distance_nm(lat1, lon1, lat, lon) / EARTH_NM
    t13, t12 = radians(bearing(lat1, lon1, lat, lon)), radians(bearing(lat1, lon1, lat2, lon2))
    return abs(asin(sin(d13) * sin(t13 - t12))) * EARTH_NM


def along_track_nm(lat, lon, lat1, lon1, lat2, lon2):
    """How far along the great circle from point 1 the point's projection lies."""
    d13 = distance_nm(lat1, lon1, lat, lon) / EARTH_NM
    xt = cross_track_nm(lat, lon, lat1, lon1, lat2, lon2) / EARTH_NM
    t13, t12 = radians(bearing(lat1, lon1, lat, lon)), radians(bearing(lat1, lon1, lat2, lon2))
    sign = 1 if cos(t13 - t12) >= 0 else -1
    return sign * abs(atan2(sqrt(max(0.0, sin(d13) ** 2 - sin(xt) ** 2)), cos(d13) * cos(xt))) * EARTH_NM


def project(lat, lon, track, dist_nm):
    """Point reached flying `dist_nm` on initial heading `track`."""
    d, t = dist_nm / EARTH_NM, radians(track)
    p1, l1 = radians(lat), radians(lon)
    p2 = asin(sin(p1) * cos(d) + cos(p1) * sin(d) * cos(t))
    l2 = l1 + atan2(sin(t) * sin(d) * cos(p1), cos(d) - sin(p1) * sin(p2))
    return degrees(p2), (degrees(l2) + 540) % 360 - 180
