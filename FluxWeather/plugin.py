###
# Copyright (c) 2018-2022, James Lu <james@overdrivenetworks.com>
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#   * Redistributions of source code must retain the above copyright notice,
#     this list of conditions, and the following disclaimer.
#   * Redistributions in binary form must reproduce the above copyright notice,
#     this list of conditions, and the following disclaimer in the
#     documentation and/or other materials provided with the distribution.
#   * Neither the name of the author of this software nor the name of
#     contributors to this software may be used to endorse or promote products
#     derived from this software without specific prior written consent.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
###
import json
import requests
import time
import threading
from datetime import datetime
import os
import shutil
import string
import urllib.error

from supybot import utils, plugins, ircutils, callbacks, world, conf, log
from supybot.commands import *
try:
    from supybot.i18n import PluginInternationalization
    _ = PluginInternationalization('FluxWeather')
except ImportError:
    # Placeholder that allows to run the plugin on a bot
    # without the i18n module
    _ = lambda x: x

from .config import BACKENDS, GEOCODE_BACKENDS
from .config import DEFAULT_FORMAT, DEFAULT_FORECAST_FORMAT, DEFAULT_FORMAT_CURRENTONLY
from .local import accountsdb
from . import formatter, request_cache as cache


HEADERS = {
    'User-agent': 'Mozilla/5.0 (compatible; Supybot/Limnoria %s; FluxWeather weather plugin; https://github.com/PickleRick83/limnoria-plugins/tree/main/FluxWeather)' % conf.version
}

class FluxWeather(callbacks.Plugin):
    """Weather plugin for Limnoria"""
    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        # We use 2 DBs: one to store preferred locations and another for location latlon (geocoding)
        self.db = accountsdb.AccountsDB("FluxWeather", 'FluxWeather.db', self.registryValue(accountsdb.CONFIG_OPTION_NAME))
        geocode_db_filename = conf.supybot.directories.data.dirize("FluxWeather-geocode.json")
        if os.path.exists(geocode_db_filename):
            try:
                with open(geocode_db_filename, encoding='utf-8') as f:
                    self.geocode_db = json.load(f)
            except Exception: # pylint: disable=broad-exception-caught
                log.warning("FluxWeather: failed to load geocode DB, creating a new one", exc_info=True)
                self.geocode_db = {}
        else:
            self.log.info("FluxWeather: Creating new geocode DB")
            self.geocode_db = {}
        world.flushers.append(self.db.flush)
        world.flushers.append(self._flush_geocode_db)

        self._last_channel = None

    def _flush_geocode_db(self):
        geocode_db_filename = conf.supybot.directories.data.dirize("FluxWeather-geocode.json")
        tmp_filename = geocode_db_filename + '.tmp'
        with open(tmp_filename, 'w', encoding='utf-8') as f:
            json.dump(self.geocode_db, f)
        shutil.move(tmp_filename, geocode_db_filename)

    def die(self):
        world.flushers.remove(self.db.flush)
        world.flushers.remove(self._flush_geocode_db)
        self.db.flush()
        self._flush_geocode_db()
        super().die()

    @staticmethod
    def _fetch_json(url):
        backend = utils.web.urlparse(url).hostname
        try:
            data = utils.web.getUrl(url, headers=HEADERS).decode('utf-8')
            return json.loads(data, strict=False)
        except (utils.web.Error, ValueError) as error:
            cause = error.__cause__
            detail = f" (HTTP {cause.code})" if isinstance(cause, urllib.error.HTTPError) else ""
            log.debug('FluxWeather: request to %s failed%s', backend, detail)
            raise callbacks.Error(f"Weather provider {backend} is unavailable{detail}.") from None

    def _nominatim_geocode(self, location):
        location = location.lower()

        url = 'https://nominatim.openstreetmap.org/search?q=%s&format=jsonv2&accept-language=en' % utils.web.urlquote(location)
        # Serialize requests to the public Nominatim service across networks.
        cls = type(self)
        with cls._sh_geo_lock:
            wait = 1.1 - (time.monotonic() - cls._sh_last_geo)
            if wait > 0:
                time.sleep(wait)
            try:
                data = self._fetch_json(url)
            finally:
                cls._sh_last_geo = time.monotonic()
        if not data:
            raise callbacks.Error("Unknown location %r from OSM/Nominatim" % location)

        data = data[0]
        # Limit location verbosity to 3 divisions (e.g. City, Province/State, Country)
        display_name = data['display_name']
        display_name_parts = display_name.split(', ')
        if len(display_name_parts) > 3:
            if display_name_parts[-2].isdigit():  # Try to remove ZIP code-like divisions
                display_name_parts.pop(-2)
            display_name = ', '.join([display_name_parts[0]] + display_name_parts[-2:])

        lat = float(data['lat'])
        lon = float(data['lon'])
        osm_id = data.get('osm_id')
        self.log.debug('FluxWeather: saving %s,%s (osm_id %s, %s) for location %s from OSM/Nominatim', lat, lon, osm_id, display_name, location)

        result = (lat, lon, display_name, osm_id, "© OpenStreetMap contributors (Nominatim)")
        return result

    def _googlemaps_geocode(self, location):
        location = location.lower()
        apikey = self.registryValue('apikeys.googlemaps')
        if not apikey:
            raise callbacks.Error("No Google Maps API key.")

        url = "https://maps.googleapis.com/maps/api/geocode/json?address={0}&key={1}".format(utils.web.urlquote(location), apikey)

        data = self._fetch_json(url)
        if data['status'] != "OK":
            raise callbacks.Error("{0} from Google Maps for location {1}".format(data['status'], location))

        data = data['results'][0]
        lat = data['geometry']['location']['lat']
        lon = data['geometry']['location']['lng']
        display_name = data['formatted_address']
        place_id = data['place_id']

        self.log.debug('FluxWeather: saving %s,%s (place_id %s, %s) for location %s from Google Maps', lat, lon, place_id, display_name, location)
        result = (lat, lon, display_name, place_id, "Google\xa0Maps")
        return result

    def _opencage_geocode(self, location):
        location = location.lower()
        apikey = self.registryValue('apikeys.opencage')
        if not apikey:
            raise callbacks.Error("No OpenCage API key.")

        url = "https://api.opencagedata.com/geocode/v1/json?q={0}&key={1}&abbrv=1&limit=1".format(utils.web.urlquote(location), apikey)

        data = self._fetch_json(url)
        if data['status']['message'] != "OK":
            raise callbacks.Error("{0} from OpenCage for location {1}".format(data['status']['message'], location))
        elif not data['results']:
            raise callbacks.Error("Unknown location %r from OpenCage" % location)

        data = data['results'][0]
        lat = data['geometry']['lat']
        lon = data['geometry']['lng']
        display_name = data['formatted']
        place_id = data['annotations']['geohash']

        self.log.debug('FluxWeather: saving %s,%s (place_id %s, %s) for location %s from OpenCage', lat, lon, place_id, display_name, location)
        result = (lat, lon, display_name, place_id, "OpenCage")
        return result

    def _weatherstack_geocode(self, location):
        location = location.lower()
        apikey = self.registryValue('apikeys.weatherstack')
        if not apikey:
            raise callbacks.Error("No weatherstack API key.")

        url = "https://api.weatherstack.com/current?access_key={0}&query={1}".format(apikey, utils.web.urlquote(location))

        data = self._fetch_json(url)
        if data.get('error'):
            raise callbacks.Error("Weatherstack could not geocode that location.")

        lat = data['location']['lat']
        lon = data['location']['lon']
        display_name = data['request']['query']
        place_id = "{0},{1}".format(lat, lon)

        self.log.debug('FluxWeather: saving %s,%s (place_id %s,%s) for location %s from weatherstack', lat, lon, place_id, display_name, location)
        result = (lat, lon, display_name, place_id, "weatherstack")
        return result

    def _geocode(self, location, geobackend=None):
        geocode_backend = geobackend or self.registryValue('geocodeBackend', channel=self._last_channel)
        if geocode_backend not in GEOCODE_BACKENDS:
            raise callbacks.Error(_("Unknown geocode backend %r. Valid ones are: %s") % (geocode_backend, ', '.join(GEOCODE_BACKENDS)))

        cache_location = location.strip().lower() if geocode_backend == "nominatim" else location
        result_pair = str((cache_location, geocode_backend))  # escape for json purposes
        if result_pair in self.geocode_db:
            # 2022-05-24: fix Nominatim returning the wrong type
            if not isinstance(self.geocode_db[result_pair][0], (int, float)):
                del self.geocode_db[result_pair]
            else:
                self.log.debug('FluxWeather: using cached latlon %s for location %r', self.geocode_db[result_pair], location)
                return self.geocode_db[result_pair]
        elif location in self.geocode_db:
            # Old DBs from < 2019-03-14 only had one field storing location, and always
            # used OSM/Nominatim. Remove these old entries and regenerate them.
            self.log.debug('FluxWeather: deleting outdated cached location %r', location)
            del self.geocode_db[location]

        backend_func = getattr(self, '_%s_geocode' % geocode_backend)
        result = backend_func(location)
        self.geocode_db[result_pair] = result  # Cache result persistently
        return result

    def _format_tmpl_temp(self, *args, **kwargs):
        displaymode = self.registryValue('units.temperature', channel=self._last_channel)
        return formatter.format_temp(displaymode, *args, **kwargs)

    def _format_tmpl_distance(self, *args, **kwargs):
        if kwargs.get('speed'):
            displaymode = self.registryValue('units.speed', channel=self._last_channel)
        else:
            displaymode = self.registryValue('units.distance', channel=self._last_channel)
        return formatter.format_distance(displaymode, *args, **kwargs)

    def _weatherstack_fetcher(self, location, geobackend=None):
        """Grabs weather data from weatherstack (formerly Apixu)."""
        apikey = self.registryValue('apikeys.weatherstack')
        if not apikey:
            raise callbacks.Error(_("Please configure the weatherstack API key in plugins.fluxweather.apikeys.weatherstack . "
                                    "Apixu users please see https://github.com/apilayer/weatherstack#readme"))
        url = 'https://api.weatherstack.com/current?' + utils.web.urlencode({
            'access_key': apikey,
            'query': location,
            'units': 'f',
        })

        data = self._fetch_json(url)

        if data.get('error'):
            raise callbacks.Error("Weatherstack could not return current conditions. Check your API plan and key.")

        currentdata = data['current']

        return {
            'location': data['request']['query'],
            'poweredby': 'weatherstack',
            'url': '',
            'current': {
                'condition': currentdata['weather_descriptions'][0],
                'temperature': self._format_tmpl_temp(f=currentdata['temperature']),
                'feels_like': self._format_tmpl_temp(f=currentdata['feelslike']),
                'humidity': formatter.format_percentage(currentdata['humidity']),
                'precip': formatter.format_precip(inches=currentdata['precip']),
                'wind': self._format_tmpl_distance(mi=currentdata['wind_speed'], speed=True),
                'wind_dir': currentdata['wind_dir'],
                'uv': formatter.format_uv(currentdata['uv_index']),
                'visibility': self._format_tmpl_distance(mi=currentdata.get('visibility')),
            }
        }

    _WWIS_CITIES_REFRESH_INTERVAL = 2592000  # 30 days
    _wwis_cities = {}
    def _wwis_load_cities(self):
        wwis_cities_cache_path = conf.supybot.directories.data.dirize("wwis-cities.json")
        if cache.check_cache_outdated(wwis_cities_cache_path, self._WWIS_CITIES_REFRESH_INTERVAL):
            # FIXME: support other languages?
            url = 'https://worldweather.wmo.int/en/json/Country_en.json'
            wwis_cities_raw = cache.get_json_save_cache(url, wwis_cities_cache_path, HEADERS)
        elif self._wwis_cities:
            # already loaded and up to date; nothing to do
            return
        else:
            wwis_cities_raw = cache.load_json_cache(wwis_cities_cache_path)

        self._wwis_cities.clear()
        # Process WWIS data to map (lat, lon) -> (cityId, cityName)
        for _membid, member_info in wwis_cities_raw['member'].items():
            if not isinstance(member_info, dict):
                continue
            for city in member_info['city']:
                lat, lon = float(city['cityLatitude']), float(city['cityLongitude'])
                self._wwis_cities[(lat, lon)] = city['cityId']

    def _wwis_get_closest_city(self, location, geobackend=None):
        # WWIS equivalent of geocode - finding the closest major city
        try:
            import haversine
        except ImportError as e:
            raise callbacks.Error("This feature requires the 'haversine' Python module - see https://pypi.org/project/haversine/") from e

        latlon = self._geocode(location, geobackend=geobackend)
        if not latlon:
            raise callbacks.Error("Unknown location %s." % location)

        lat, lon, _display_name, _geocodeid, geocode_backend = latlon
        self._wwis_load_cities()

        closest_cities = sorted(self._wwis_cities, key=lambda k: haversine.haversine((lat, lon), k))
        return self._wwis_cities[closest_cities[0]], geocode_backend

    def _wwis_get_current(self):
        # Load current conditions (wind, humidity, ...)
        # These are served from a separate endpoint with all(!) locations at once!
        wwis_current_cache_path = conf.supybot.directories.data.dirize("wwis-current.json")

        if cache.check_cache_outdated(wwis_current_cache_path, self._WWIS_CURRENT_REFRESH_INTERVAL):
            url = 'https://worldweather.wmo.int/en/json/present.json'
            return cache.get_json_save_cache(url, wwis_current_cache_path, HEADERS)
        return cache.load_json_cache(wwis_current_cache_path)

    _WWIS_CURRENT_REFRESH_INTERVAL = 300     # 5 minutes
    _wwis_current = None
    def _wwis_fetcher(self, location, geobackend=None):
        """Grabs weather data from the World Weather Information Service."""
        cityid, geocode_backend = self._wwis_get_closest_city(location, geobackend=geobackend)

        # Load forecast and city metadata (name, country, etc.)
        # I don't bother caching these because they're unique to every city
        city_url = f'https://worldweather.wmo.int/en/json/{cityid}_en.json'
        log.debug('FluxWeather: fetching city info & forecasts for %r from %s', location, city_url)
        city_data = self._fetch_json(city_url)
        city_data = city_data['city']

        # Load current conditions (wind, humidity, ...)
        # These are served from a separate endpoint with all(!) locations at once!
        # The file altogether is sizable (~1MB), so I cached them to disk
        wwis_current_cache_path = conf.supybot.directories.data.dirize("wwis-current.json")
        if cache.check_cache_outdated(wwis_current_cache_path, self._WWIS_CURRENT_REFRESH_INTERVAL):
            url = 'https://worldweather.wmo.int/en/json/present.json'
            self._wwis_current = cache.get_json_save_cache(url, wwis_current_cache_path, HEADERS)
        elif not self._wwis_current:
            # First run, e.g. after reload
            self._wwis_current = cache.load_json_cache(wwis_current_cache_path)
        current_data = self._wwis_current

        display_name = f"{city_data['cityName']}, " \
                       f"{city_data['member']['shortMemName'] or city_data['member']['memName']}"

        current_data_city = None
        for current_data_city in current_data['present'].values():
            # FIXME: This is really inefficient; I have no idea why current city info isn't already
            # indexed by city ID ...
            if current_data_city['cityId'] == cityid:
                break
        if not current_data_city:
            raise ValueError(f"Could not find current conditions for cityID {cityid} ({display_name})")
        return {
            'location': display_name,
            'poweredby': 'WWIS+' + geocode_backend,
            'url': f'https://worldweather.wmo.int/en/city.html?cityId={cityid}',
            'current': {
                'condition': current_data_city["wxdesc"],
                'temperature': self._format_tmpl_temp(c=current_data_city['temp']) if current_data_city['temp'] else _("N/A"),
                'feels_like': _("N/A"),
                'humidity': formatter.format_percentage(current_data_city['rh']) if current_data_city['rh'] else _("N/A"),
                'precip': _("N/A"),
                'wind': self._format_tmpl_distance(km=float(current_data_city['ws'])*3.6, speed=True) if current_data_city['ws'] else _("N/A"),
                'wind_gust': _("N/A"),
                'wind_dir': current_data_city['wd'],
                'uv': _("N/A"),
                'visibility': _("N/A"),
            },
            'forecast': [{'dayname': formatter.get_dayname(forecastdata['forecastDate'], -1,
                                                           fallback=forecastdata['forecastDate']),
                          'max': self._format_tmpl_temp(c=int(forecastdata['maxTemp']) if forecastdata['maxTemp'] else None),
                          'min': self._format_tmpl_temp(c=int(forecastdata['minTemp']) if forecastdata['minTemp'] else None),
                          'summary': forecastdata.get('weather', 'N/A')}
                        for forecastdata in city_data['forecast']['forecastDay']]
        }

    def _pirateweather_fetcher(self, location, geobackend=None):
        """Grabs weather data from Pirate Weather."""
        apikey = self.registryValue('apikeys.pirateweather')
        if not apikey:
            raise callbacks.Error(_("Please configure the Pirate Weather API key in plugins.fluxweather.apikeys.pirateweather."))

        # Convert location to lat,lon first
        latlon = self._geocode(location, geobackend=geobackend)
        if not latlon:
            raise callbacks.Error("Unknown location %s." % location)

        lat, lon, display_name, geocodeid, geocode_backend = latlon

        # We don't use minutely or hourly data; alerts are not supported
        url = 'https://api.pirateweather.net/forecast/%s/%s,%s?units=us&exclude=minutely,hourly,alerts' % (apikey, lat, lon)

        data = self._fetch_json(url)
        currentdata = data['currently']

        # N.B. Dark Sky docs tell to not expect any values to exist except the timestamp attached to the response
        return {
            'location': display_name,
            'poweredby': 'Pirate\xa0Weather+' + geocode_backend,
            'url': 'https://merrysky.net/forecast/%s,%s' % (lat, lon),
            'current': {
                'condition': currentdata.get('summary', 'N/A'),
                'temperature': self._format_tmpl_temp(f=currentdata.get('temperature')),
                'feels_like': self._format_tmpl_temp(f=currentdata.get('apparentTemperature')),
                'humidity': formatter.format_percentage(currentdata.get('humidity')),
                'precip': formatter.format_precip(mm=currentdata.get('precipIntensity')),
                'wind': self._format_tmpl_distance(mi=currentdata.get('windSpeed', 0), speed=True),
                'wind_gust': self._format_tmpl_distance(mi=currentdata.get('windGust', 0), speed=True),
                'wind_dir': formatter.wind_direction(currentdata.get('windBearing')),
                'uv': formatter.format_uv(currentdata.get('uvIndex')),
                'visibility': self._format_tmpl_distance(mi=currentdata.get('visibility')),
            },
            'forecast': [{'dayname': formatter.get_dayname(forecastdata['time'], idx, tz=data['timezone']),
                          'max': self._format_tmpl_temp(f=forecastdata.get('temperatureHigh')),
                          'min': self._format_tmpl_temp(f=forecastdata.get('temperatureLow')),
                          'summary': forecastdata.get('summary', 'N/A').rstrip('.')} for idx, forecastdata in enumerate(data['daily']['data'])]
        }

    def _openweathermap_fetcher(self, location, geobackend=None):
        """Grabs weather data from OpenWeatherMap."""
        apikey = self.registryValue('apikeys.openweathermap')
        if not apikey:
            raise callbacks.Error(_("Please configure the OpenWeatherMap API key in plugins.fluxweather.apikeys.openweathermap"))

        # Convert location to lat,lon first
        latlon = self._geocode(location, geobackend=geobackend)
        if not latlon:
            raise callbacks.Error("Unknown location %s." % location)

        lat, lon, __, ___, geocode_backend = latlon
        url = 'https://api.openweathermap.org/data/2.5/weather?' + utils.web.urlencode({
            'appid': apikey,
            'lat': lat,
            'lon': lon,
            'units': 'imperial',
        })

        data = self._fetch_json(url)

        output = {
            'location': '%s, %s' % (data['name'], data['sys']['country']),
            'poweredby': 'OpenWeatherMap+' + geocode_backend,
            'url': 'https://openweathermap.org/weathermap?' + utils.web.urlencode({
                'lat': lat,
                'lon': lon,
                'zoom': 12
            }),
            # Unfortunately not all of the fields we use are available
            'current': {
                'condition': data['weather'][0]['description'],
                'temperature': self._format_tmpl_temp(f=data['main']['temp']),
                'feels_like': self._format_tmpl_temp(f=data['main']['feels_like']),
                'humidity': formatter.format_percentage(data['main']['humidity']),
                'precip': 'N/A',
                'wind': self._format_tmpl_distance(mi=data['wind']['speed'], speed=True),
                'wind_gust': 'N/A',
                'wind_dir': formatter.wind_direction(data['wind']['deg']),
                'uv': 'N/A',  # Requires a separate API call
                'visibility': self._format_tmpl_distance(km=data['visibility']/1000),
            }
        }
        tzoffset = data['timezone']

        # Get extended forecast (a separate API call)
        url = 'https://api.openweathermap.org/data/2.5/forecast?' + utils.web.urlencode({
            'appid': apikey,
            'lat': lat,
            'lon': lon,
            'units': 'imperial',
        })
        data = self._fetch_json(url)

        # OWM's 5 day forecast gives data by 3 hour intervals. The actual daily forecast
        # requires a subscription.
        output['forecast'] = [
            {'dayname': formatter.get_dayname(forecast['dt'], -1, fallback=forecast['dt_txt']),
             'max': self._format_tmpl_temp(f=forecast['main']['temp_max']),
             'min': self._format_tmpl_temp(f=forecast['main']['temp_min']),
             'summary': forecast['weather'][0]['description']}
            # grab data every 6 hours, excluding first pocket
            for forecast in data['list'][1::2]
        ]
        return output

    def _format_weather(self, data, channel, forecast=False):
        """
        Formats and returns current conditions.
        """
        # Work around IRC length limits for config opts...
        data['c'] = data['current']
        data['f'] = data.get('forecast')

        flat_data = formatter.flatten_subdicts(data)
        if flat_data.get('url'):
            flat_data['url'] = utils.str.url(flat_data['url'])

        forecast_available = bool(data.get('forecast'))
        if forecast:  # --forecast option was given
            if forecast_available:
                fmt = self.registryValue('outputFormat.forecast', channel=channel) or DEFAULT_FORECAST_FORMAT
            else:
                raise callbacks.Error(_("Extended forecast info is not available from this backend."))
        else:
            if forecast_available:
                fmt = self.registryValue('outputFormat', channel=channel) or DEFAULT_FORMAT
            else:
                fmt = self.registryValue('outputFormat.currentOnly', channel=channel) or DEFAULT_FORMAT_CURRENTONLY
        template = string.Template(fmt)

        output = template.safe_substitute(flat_data)

        if self.registryValue('stripFormatting', channel=channel):
            output = ircutils.stripFormatting(output)
        elif self.registryValue('stripColors', channel=channel):
            output = ircutils.stripColor(output)
        return output

    @wrap([getopts({'user': 'nick', 'backend': None, 'weather-backend': None, 'geocode-backend': None, 'forecast': ''}), additional('text')])
    def weather(self, irc, msg, args, optlist, location):
        """[--user <othernick>] [--weather-backend/--backend <weather backend>] [--geocode-backend <geocode backend>] [--forecast] [<location>]

        Fetches weather and forecast information for <location>. <location> can be left blank if you have a previously set location (via 'setweather').

        If --forecast is specified, show an extended (default: 5-day) forecast for <location>.

        If the --user option is specified, show weather for the saved location of that nick, instead of the caller's.

        If either --weather-backend/--backend or --geocode-backend is specified, will override the default backends if provided backend is available.
        """
        optlist = dict(optlist)
        self._last_channel = msg.channel

        # Default to the caller
        if optlist.get('user'):
            try:
                hostmask = irc.state.nickToHostmask(optlist['user'])
            except KeyError:
                irc.error(_("I don't know who %r is.") % optlist['user'], Raise=True)
        else:
            hostmask = msg.prefix
        # Can be specified location or default one in DB
        location = location or self.db.get(hostmask)

        if not location:
            irc.error(_("I did not find a preset location for you. Please set one via 'setweather <location>'."), Raise=True)

        weather_backend = optlist.get('weather-backend') or optlist.get('backend') or self.registryValue('defaultBackend', msg.args[0])
        if weather_backend not in BACKENDS:
            irc.error(_("Unknown weather backend %s. Valid ones are: %s") % (weather_backend, ', '.join(BACKENDS)), Raise=True)
        geocode_backend = optlist.get('geocode-backend', self.registryValue('geocodeBackend', msg.args[0]))

        backend_func = getattr(self, '_%s_fetcher' % weather_backend)
        raw_data = backend_func(location, geocode_backend)

        s = self._format_weather(raw_data, msg.channel, forecast='forecast' in optlist)

        irc.reply(s)

    @wrap([getopts({'user': 'nick', 'backend': None}), 'text'])
    def geolookup(self, irc, msg, args, optlist, location):
        """[--backend <backend>] <location>

        Looks up <location> using a geocoding backend.
        """
        optlist = dict(optlist)
        self._last_channel = msg.channel
        geocode_backend = optlist.get('backend', self.registryValue('geocodeBackend', msg.args[0]))

        data = self._geocode(location, geobackend=geocode_backend)
        lat, lon, display_name, place_id, backend = data

        s = 'From %s: \x02%s\x02 [ID: %s] \x02%s,%s' % (backend, display_name, place_id, lat, lon)
        irc.reply(s)

    @wrap(['text'])
    def setweather(self, irc, msg, args, location):
        """<location>

        Saves the weather location for your bot account, or hostmask if you are not registered.
        """
        self.db.set(msg.prefix, location)
        irc.replySuccess()

    @wrap([getopts({'geocode-backend': None}), "text"])
    def aqi(self, irc, msg, args, optlist, location):
        """[--geocode-backend <backend>] <location>

        Looks up Air Quality Index information for <location> using aqicn.org.

        --geocode-backend can be set to "native" or any geocoding backend supported by the FluxWeather plugin. If nothing is given, this defaults to the backend set in 'plugins.fluxweather.geocodeBackend'

        --geocode-backend native refers aqicn's built-in city search, which supports basic city names as well as aqicn station IDs in the form "@1234".
        """
        apikey = self.registryValue("apiKeys.aqicn")
        if not apikey:
            irc.error("The API Key is not set. Please set it via the 'plugins.fluxweather.apikeys.aqicn' config "
                      "variable. You can sign up for an API key at https://aqicn.org/api", Raise=True)

        # We can use aqicn.org's builtin search or one of FluxWeather's geocoding backends
        geocode_backend = dict(optlist).get('geocode-backend')
        if geocode_backend not in {'', 'native'}:
            result = self._geocode(location, geobackend=geocode_backend)

            # Set location to geo:lat:lon, per https://aqicn.org/json-api/doc/#api-Geolocalized_Feed-GetGeolocFeed
            location = 'geo:%s;%s' % (result[0], result[1])

        url = 'https://api.waqi.info/feed/%s/?%s' % (utils.web.urlquote(location), utils.web.urlencode({'token': apikey}))

        data = self._fetch_json(url)

        if data['status'] == 'error':
            irc.error('The AQICN provider could not complete that request.', Raise=True)
        else:
            # AQI value: usually a number, except for when there's no data (a literal '-')
            aqino = data['data']['aqi']

            placename = data['data']['city']['name']
            infourl = data['data']['city']['url']
            attribs = [obj['name'] for obj in data['data']['attributions']]

            formatted_aqi = formatter.format_aqi(aqino)
            s = format(_('%s :: %s %u; from %L'), ircutils.bold(placename), formatted_aqi, infourl, attribs)
            irc.reply(s)


    _sh_cache = {}
    _sh_cache_lock = threading.RLock()
    _sh_geo_lock = threading.RLock()
    _sh_last_geo = 0

    _sh_conditions = {
        0: "Clear",
        1: "Mostly Clear",
        2: "Partly Cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Freezing Fog",
        51: "Light Drizzle",
        53: "Drizzle",
        55: "Heavy Drizzle",
        56: "Freezing Drizzle",
        57: "Heavy Freezing Drizzle",
        61: "Light Rain",
        63: "Rain",
        65: "Heavy Rain",
        66: "Freezing Rain",
        67: "Heavy Freezing Rain",
        71: "Light Snow",
        73: "Snow",
        75: "Heavy Snow",
        77: "Snow Grains",
        80: "Light Showers",
        81: "Showers",
        82: "Heavy Showers",
        85: "Snow Showers",
        86: "Heavy Snow Showers",
        95: "Thunderstorms",
        96: "Thunderstorms with Hail",
        99: "Severe Thunderstorms with Hail"
    }

    def _sh_location(self, msg, location):
        location = location or self.db.get(msg.prefix)
        if not location:
            raise callbacks.Error(
                "Set your location with !setlocation <city>."
            )

        backend = self.registryValue('geocodeBackend', channel=msg.channel)
        return self._geocode(location, geobackend=backend)

    def _sh_request(self, url, params, ttl=300):
        key = (url, tuple(sorted(params.items())))
        with self._sh_cache_lock:
            now = time.monotonic()
            cached = self._sh_cache.get(key)

            if cached and cached[0] > now:
                return cached[1]

            try:
                response = requests.get(
                    url,
                    params=params,
                    headers={
                        "User-Agent":
                        HEADERS['User-agent']
                    },
                    timeout=15
                )
                response.raise_for_status()
                data = response.json()
            except (requests.RequestException, ValueError):
                raise callbacks.Error(
                    "Weather provider temporarily unavailable."
                )

            if len(self._sh_cache) >= 512:
                self._sh_cache.clear()

            self._sh_cache[key] = (
                time.monotonic() + ttl, data
            )
            return data

    @staticmethod
    def _sh_attributed_location(name, source):
        if source in ("OSM/Nominatim", "© OpenStreetMap contributors (Nominatim)"):
            return f"{name} (© OpenStreetMap contributors)"
        return name

    def _sh_weather(self, msg, location):
        lat, lon, name, _, source = self._sh_location(msg, location)
        name = self._sh_attributed_location(name, source)

        data = self._sh_request(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": lat,
                "longitude": lon,
                "timezone": "auto",
                "forecast_days": 5,
                "current": (
                    "temperature_2m,relative_humidity_2m,"
                    "apparent_temperature,weather_code,"
                    "wind_speed_10m,wind_direction_10m,"
                    "wind_gusts_10m"
                ),
                "hourly": (
                    "temperature_2m,weather_code,"
                    "precipitation_probability"
                ),
                "daily": (
                    "weather_code,temperature_2m_max,"
                    "temperature_2m_min,sunrise,sunset,"
                    "uv_index_max,precipitation_probability_max"
                )
            }
        )
        return name, data

    def _sh_temp(self, value):
        if value is None:
            return "N/A"
        return f"{value * 1.8 + 32:.0f}°F/{value:.0f}°C"

    def _sh_wind(self, value):
        if value is None:
            return "N/A"
        return f"{value / 1.609344:.0f} mph/{value:.0f} km/h"

    def _sh_color(self, text, color):
        colors = {
            "white": "00",
            "black": "01",
            "blue": "02",
            "green": "03",
            "red": "04",
            "brown": "05",
            "purple": "06",
            "orange": "07",
            "yellow": "08",
            "light green": "09",
            "cyan": "10",
            "light cyan": "11",
            "light blue": "12",
            "pink": "13",
            "gray": "14",
            "grey": "14",
            "light gray": "15",
            "light grey": "15"
        }
        code = colors.get(color.lower(), "14")
        return "\x03" + code + str(text) + "\x03"

    def _sh_condition(self, code):
        text = self._sh_conditions.get(code, "Unknown")
        color = "gray"
        if code in (0, 1, 2):
            color = "yellow"
        elif code in (71, 73, 75, 77, 85, 86):
            color = "white"
        elif code in (95, 96, 99):
            color = "purple"
        elif isinstance(code, int) and code >= 51:
            color = "light blue"
        return self._sh_color(text, color)

    @wrap([additional("text")])
    def w(self, irc, msg, args, location):
        """[<location>]

        Displays detailed current weather.
        """

        name, data = self._sh_weather(msg, location)
        c = data["current"]
        d = data["daily"]

        high = self._sh_color(
            self._sh_temp(d["temperature_2m_max"][0]), "red"
        )
        low = self._sh_color(
            self._sh_temp(d["temperature_2m_min"][0]),
            "light blue"
        )

        direction = formatter.wind_direction(
            c["wind_direction_10m"]
        )

        irc.reply(
            f"{ircutils.bold(name)} | "
            f"{self._sh_condition(c['weather_code'])} | "
            f"{self._sh_temp(c['temperature_2m'])} | "
            f"High: {high} | Low: {low} | "
            f"Feels Like: {self._sh_temp(c['apparent_temperature'])} | "
            f"Humidity: {c['relative_humidity_2m']}% | "
            f"Wind: {direction} {self._sh_wind(c['wind_speed_10m'])} | "
            f"Gusts: {self._sh_wind(c['wind_gusts_10m'])} | "
            "Open-Meteo"
        )

    @wrap([additional("text")])
    def fc(self, irc, msg, args, location):
        """[<location>]

        Displays a five-day weather forecast.
        """

        name, data = self._sh_weather(msg, location)
        d = data["daily"]
        days = []

        for i in range(min(5, len(d["time"]))):
            day = datetime.fromisoformat(
                d["time"][i]
            ).strftime("%a")

            high = self._sh_color(
                self._sh_temp(d["temperature_2m_max"][i]),
                "red"
            )
            low = self._sh_color(
                self._sh_temp(d["temperature_2m_min"][i]),
                "light blue"
            )
            rain = d["precipitation_probability_max"][i]
            rain = f"{rain}%" if rain is not None else "N/A"

            days.append(
                f"{ircutils.bold(day)}: "
                f"{self._sh_condition(d['weather_code'][i])} "
                f"H: {high} L: {low} Rain: {rain}"
            )

        self._sh_send(irc, [
            f"{ircutils.bold(name)} | 5-Day Forecast | Open-Meteo",
            " | ".join(days[:2]),
            " | ".join(days[2:])
        ])

    @wrap(["text"])
    def setlocation(self, irc, msg, args, location):
        """<location>

        Saves your personal default weather location.
        """

        _, _, name, _, _ = self._sh_location(msg, location)
        self.db.set(msg.prefix, location)
        irc.reply(f"Your default location has been saved as {name}.")


    # Shared weather output protection
    _sh_output_locks = {}
    _sh_output_guard = threading.Lock()
    _sh_output_last = {}

    def _sh_send(self, irc, lines):
        network = irc.getRealIrc().network

        with self._sh_output_guard:
            lock = self._sh_output_locks.setdefault(
                network, threading.Lock()
            )

        with lock:
            for index, line in enumerate(lines):
                line = str(line).replace("\r", " ").replace("\n", " ")

                # Limit payload by UTF-8 byte length.
                raw = line.encode("utf-8")
                if len(raw) > 350:
                    line = raw[:340].decode(
                        "utf-8", errors="ignore"
                    ) + "...\x0f"

                last = self._sh_output_last.get(network, 0)
                delay = 2.0 if index >= 3 else 1.0
                wait = delay - (time.monotonic() - last)

                if wait > 0:
                    time.sleep(wait)

                irc.reply(line)
                self._sh_output_last[network] = time.monotonic()

    @wrap([additional("text")])
    def hfc(self, irc, msg, args, location):
        """[<location>]

        Displays the next twelve hours of weather.
        """

        name, data = self._sh_weather(msg, location)
        hourly = data["hourly"]
        current = data["current"]["time"]

        indexes = [
            i for i, stamp in enumerate(hourly["time"])
            if stamp >= current
        ][:12]

        entries = []

        for i in indexes:
            hour = datetime.fromisoformat(
                hourly["time"][i]
            ).strftime("%I%p").lstrip("0")

            rain = hourly["precipitation_probability"][i]
            rain = f"{rain}%" if rain is not None else "N/A"

            entries.append(
                f"{ircutils.bold(hour)}: "
                f"{self._sh_condition(hourly['weather_code'][i])} "
                f"{self._sh_temp(hourly['temperature_2m'][i])} "
                f"Rain: {rain}"
            )

        lines = [
            f"{ircutils.bold(name)} | "
            "12-Hour Forecast | Open-Meteo"
        ]

        for i in range(0, len(entries), 4):
            lines.append(" | ".join(entries[i:i+4]))

        self._sh_send(irc, lines)

    @wrap([additional("text")])
    def aq(self, irc, msg, args, location):
        """[<location>]

        Displays air quality and UV information.
        """

        lat, lon, name, _, source = self._sh_location(msg, location)
        name = self._sh_attributed_location(name, source)

        data = self._sh_request(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            {
                "latitude": lat,
                "longitude": lon,
                "current": "us_aqi,pm2_5,pm10,uv_index"
            }
        )

        c = data["current"]
        aqi = c.get("us_aqi")
        uv = c.get("uv_index")

        if aqi is None:
            quality, color = "Unavailable", "gray"
        elif aqi <= 50:
            quality, color = "Good", "green"
        elif aqi <= 100:
            quality, color = "Moderate", "yellow"
        elif aqi <= 150:
            quality, color = "Unhealthy for Sensitive Groups", "orange"
        elif aqi <= 200:
            quality, color = "Unhealthy", "red"
        elif aqi <= 300:
            quality, color = "Very Unhealthy", "purple"
        else:
            quality, color = "Hazardous", "brown"

        if uv is None:
            uv_level = "Unavailable"
        elif uv < 3:
            uv_level = "Low"
        elif uv < 6:
            uv_level = "Moderate"
        elif uv < 8:
            uv_level = "High"
        elif uv < 11:
            uv_level = "Very High"
        else:
            uv_level = "Extreme"

        def value(v):
            return "N/A" if v is None else str(v)

        self._sh_send(irc, [
            f"{ircutils.bold(name)} | "
            f"US AQI: {self._sh_color(value(aqi) + ' (' + quality + ')', color)} | "
            f"PM2.5: {value(c.get('pm2_5'))} ug/m3 | "
            f"PM10: {value(c.get('pm10'))} ug/m3 | "
            f"UV: {value(uv)} ({uv_level}) | Open-Meteo/CAMS"
        ])

    @wrap([additional("text")])
    def sun(self, irc, msg, args, location):
        """[<location>]

        Displays sunrise, sunset and daylight duration.
        """

        name, data = self._sh_weather(msg, location)
        daily = data["daily"]

        if not daily["sunrise"][0] or not daily["sunset"][0]:
            self._sh_send(irc, [
                f"{name} | Sunrise or sunset unavailable today."
            ])
            return

        rise = datetime.fromisoformat(daily["sunrise"][0])
        sunset = datetime.fromisoformat(daily["sunset"][0])

        minutes = int((sunset - rise).total_seconds() / 60)
        hours, mins = divmod(minutes, 60)

        sunrise_text = rise.strftime("%I:%M %p").lstrip("0")
        sunset_text = sunset.strftime("%I:%M %p").lstrip("0")
        tz = data.get("timezone_abbreviation", "Local time")

        self._sh_send(irc, [
            f"{ircutils.bold(name)} | "
            f"Sunrise: {self._sh_color(sunrise_text, 'yellow')} | "
            f"Sunset: {self._sh_color(sunset_text, 'orange')} | "
            f"Daylight: {hours}h {mins:02d}m | "
            f"Timezone: {tz} | Open-Meteo"
        ])

    @wrap([additional("text")])
    def alerts(self, irc, msg, args, location):
        """[<location>]

        Displays official NOAA/NWS weather alerts.
        """

        import re

        lat, lon, name, _, source = self._sh_location(msg, location)

        # Determine whether Nominatim identifies a US location.
        country = name.rsplit(",", 1)[-1].strip().lower()
        name = self._sh_attributed_location(name, source)

        if country not in (
            "united states", "usa", "us",
            "united states of america", "puerto rico",
            "guam", "american samoa",
            "united states virgin islands"
        ):
            irc.reply(
                f"{name} | Official NOAA/NWS alert "
                "coverage unavailable for this location."
            )
            return

        data = self._sh_request(
            "https://api.weather.gov/alerts/active",
            {"point": f"{lat:.4f},{lon:.4f}"},
            ttl=60
        )

        features = data.get("features")

        if not isinstance(features, list):
            raise callbacks.Error(
                "Unable to verify NOAA/NWS alerts."
            )

        if not features:
            self._sh_send(irc, [
                f"{ircutils.bold(name)} | " +
                self._sh_color(
                    "No active NOAA/NWS weather alerts.",
                    "green"
                )
            ])
            return

        rank = {
            "Extreme": 4,
            "Severe": 3,
            "Moderate": 2,
            "Minor": 1,
            "Unknown": 0
        }

        features.sort(
            key=lambda item: rank.get(
                item.get("properties", {}).get("severity"), 0
            ),
            reverse=True
        )

        lines = [
            f"{ircutils.bold(name)} | "
            f"{len(features)} active NOAA/NWS alert(s)"
        ]

        def clean(text):
            return " ".join(str(text or "").split())

        def when(value):
            if not value:
                return "Not specified"
            try:
                return datetime.fromisoformat(value).strftime(
                    "%a %b %d %I:%M %p UTC%z"
                )
            except ValueError:
                return value

        # Show up to three alerts to limit channel flooding.
        for feature in features[:3]:
            a = feature.get("properties", {})
            event = a.get("event") or "Weather Alert"
            severity = a.get("severity") or "Unknown"

            if severity == "Extreme" or "Emergency" in event:
                color = "red"
            elif "Warning" in event:
                color = "orange"
            elif "Watch" in event:
                color = "yellow"
            else:
                color = "light blue"

            lines.append(
                self._sh_color(
                    ircutils.bold(event.upper()), color
                ) +
                f" | Severity: {severity} | "
                f"Urgency: {a.get('urgency') or 'Unknown'} | "
                f"Certainty: {a.get('certainty') or 'Unknown'}"
            )

            lines.append(
                f"Starts: {when(a.get('onset') or a.get('effective'))} | "
                f"Ends: {when(a.get('ends') or a.get('expires'))}"
            )

            description = a.get("description") or ""

            sections = re.findall(
                r"(?:^|\n)\s*\*?\s*"
                r"(WHAT|WHERE|WHEN|IMPACTS|ADDITIONAL DETAILS)"
                r"\s*(?:\.\.\.|:)\s*(.*?)"
                r"(?=\n\s*\*?\s*[A-Z][A-Z ]{2,}"
                r"(?:\.\.\.|:)|\Z)",
                description,
                flags=re.S
            )

            if sections:
                for label, content in sections:
                    lines.append(
                        f"{ircutils.bold(label.title())}: "
                        f"{clean(content)}"
                    )
            elif description:
                lines.append(
                    "Details: " + clean(description)
                )

            if a.get("instruction"):
                lines.append(
                    "Official instructions (excerpt): " +
                    clean(a["instruction"])
                )

            lines.append(
                f"Issued by: "
                f"{a.get('senderName') or 'National Weather Service'}"
            )


        if len(features) > 3:
            lines.append(
                f"{len(features)-3} additional alert(s) not displayed. "
                "See https://www.weather.gov/"
            )

        self._sh_send(irc, lines)


Class = FluxWeather


# vim:set shiftwidth=4 softtabstop=4 expandtab textwidth=79:
