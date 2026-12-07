## Running tests

Use Python 3.14 and install the development dependencies:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests
```

The coordinator tests use Home Assistant's real coordinator and mock only the
cloud API and clock; they do not contact Tecnosystemi servers.

## Technical details

This repository contains a Home Assistant integration to support the air conditioning 
management systems from [Tecnosystemi](https://www.tecnosystemi.com).

The support uses the API endpoints used by the Android and iOS apps, which are not 
publicly documented. The protocol has been reverse-engineered starting from the 
apps themselves. 

This integration should be considered in an **alpha** state at the moment: it works 
with my setup, that consists in a [Polaris 5X](https://www.tecnosystemi.com/en/pro/products/galaxy/proair-multi-zone-control>
 in a [ProAir](https://www.tecnosystemi.com/en/pro/products/galaxy/proair-multi-zone-control-system) 
system (referred to as the [Galaxy series](https://www.tecnosystemi.com/en/pro/products/galaxy/proair-multi-zone-control-sys>

