
from supybot.setup import plugin_setup

plugin_setup(
    'FluxWeather',
    install_requires=[
        'requests',
        'pendulum',
        'haversine',
    ],
)
