# Skylark HX-42 Drone Maintenance Guide

Fictional test document for Phase 2 parsers. Maintenance bulletin code **MNT-7781**.

## Rotor Inspection

Inspect all four rotors every **38 flight hours**. Tighten each rotor nut to **3.7 Nm**.
A rotor blade with a chip deeper than 0.6 mm must be replaced with part **RB-1129**.

![Cooling loop diagram](cooling-loop-diagram.svg)

## Battery Bay

The battery bay holds two **Volta-9** packs rated at 22.2 V. Store spare packs at 40 % charge.

![Battery bay photo](images/battery-bay-hx42.png "Battery bay, top view")

## Service Intervals

| Component | Interval | Part code |
|---|---|---|
| Rotor nuts | 38 flight hours | RB-1129 |
| Volta-9 battery | 210 charge cycles | VB-0904 |
| Gimbal damper | 6 months | GD-5530 |

## Status Badge

<svg xmlns="http://www.w3.org/2000/svg" width="220" height="40" viewBox="0 0 220 40">
  <title>Airworthiness badge</title>
  <desc>Badge showing the HX-42 airworthiness status.</desc>
  <rect width="220" height="40" rx="6" fill="#16a34a"/>
  <text x="12" y="26" fill="#ffffff">Airworthy until 2027-05-31</text>
</svg>

## Telemetry Check Script

```python
def rotor_torque_ok(measured_nm: float) -> bool:
    """HX-42 rotor nuts must be within 3.7 Nm +/- 0.2."""
    return abs(measured_nm - 3.7) <= 0.2


print(rotor_torque_ok(3.65))  # True
```

## Sign-off

Maintenance lead **Ilse Varga** signs every MNT-7781 checklist.
