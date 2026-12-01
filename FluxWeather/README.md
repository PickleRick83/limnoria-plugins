# FluxWeather

Weather, forecasts, air quality, sunrise and sunset, and U.S. National Weather Service alerts for Limnoria. FluxWeather is a fork of [NuWeather by James Lu and contributors](https://github.com/jlu5/SupyPlugins/tree/master/NuWeather), with the additional commands developed for Flux on SystemHalt.

## Install

1. Copy the entire `FluxWeather` directory into one of your bot's configured plugin directories.
2. Install the dependencies into the same Python environment as Limnoria. For a virtualenv, activate it and run `python -m pip install -r /path/to/FluxWeather/requirements.txt`. For pipx, use `pipx inject limnoria requests pendulum haversine`.
3. As the bot owner, run `!load FluxWeather` with your bot's command prefix.

FluxWeather registers configuration under `supybot.plugins.FluxWeather` and stores saved locations in its own `FluxWeather.db` in Limnoria's data directory. Save a location with `!setlocation <city>` or supply a location on each command.

## Commands

| Example | Result |
| --- | --- |
| `!w Knoxville, Tennessee` | Current conditions, temperature, humidity, wind and gusts. |
| `!fc Knoxville, Tennessee` | Five-day forecast with highs, lows, and precipitation chances. |
| `!hfc Knoxville, Tennessee` | Next 12 hours of temperature, conditions, and precipitation chances. |
| `!aq Knoxville, Tennessee` | U.S. AQI, particulate matter, and UV when available. |
| `!sun Knoxville, Tennessee` | Sunrise, sunset, and daylight duration in local time. |
| `!alerts Knoxville, Tennessee` | Up to three active NOAA/NWS alerts for a supported U.S. location. Use [weather.gov](https://www.weather.gov/) for the complete official alerts. |
| `!setlocation Knoxville, Tennessee` | Save a default location for the commands above. |
| `!weather --forecast Berlin` | Use the original weather command with the configured backend. |
| `!setweather Berlin` | Save a location directly. |
| `!geolookup Berlin` | Show the geocoder's matching location and coordinates. |
| `!aqi Beijing` | Query AQICN after configuring an API key. |

The saved location is shared by `setlocation` and `setweather`. The original `weather --user <nick>` option can show weather for another user's saved location. Save a city or general area if you prefer to keep your exact location private.

If another plugin provides the same command, qualify it with the plugin name, for example `!fluxweather w Berlin`.

## Providers and settings

- The short forecast commands use [Open-Meteo](https://open-meteo.com/) and its [air quality API](https://open-meteo.com/en/docs/air-quality-api). These commands use the public endpoints for non-commercial use. Review [Open-Meteo's terms and attribution requirements](https://open-meteo.com/en/terms) before deploying.
- `alerts` queries the [NOAA/NWS API](https://www.weather.gov/documentation/services-web-api) and reports active alerts for supported U.S. locations. Provider outages or unsupported locations produce a separate response.
- Location searches use the configured geocoding backend. The default is Nominatim, with location data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The [public Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) limits requests to one per second across an application, requires attribution and caching, and restricts bulk use. FluxWeather caches results and spaces requests within one bot process. Use a different backend for higher-volume or multi-instance deployments that would exceed the public service's limits.
- `weather` uses OpenWeatherMap by default. The original backend options also include Pirate Weather, weatherstack over HTTPS, and WWIS. WWIS needs no API key and has limited city coverage.
- Google Maps, OpenCage, and weatherstack are alternate geocoding backends. Configure provider keys privately as the bot owner.

```text
!config supybot.plugins.FluxWeather.apikeys.openweathermap YOUR_KEY
!config supybot.plugins.FluxWeather.apikeys.aqicn YOUR_KEY
!config supybot.plugins.FluxWeather.apikeys.opencage YOUR_KEY
!config supybot.plugins.FluxWeather.geocodeBackend opencage
```

Use `!config help supybot.plugins.FluxWeather.defaultBackend` and `!config help supybot.plugins.FluxWeather.geocodeBackend` to see the configured options. For a no-key test of the original weather command, try `!weather --backend wwis London`.

## License

FluxWeather retains [NuWeather's BSD 3-Clause license and copyright notices](LICENSE). The included `weather-migrate.py` converts location data from the older Weather plugin's SQLite database. Run `python weather-migrate.py --help` for usage. It overwrites its output path, so use a new destination or back it up first. Set `supybot.plugins.FluxWeather.DBAddressingMode` to `nicks` if you migrate that nick-indexed database.
