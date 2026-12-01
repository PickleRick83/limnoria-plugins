# Cocktail

Find cocktail recipes by name or pick a random recipe from TheCocktailDB.

Load it as the bot owner with `!load Cocktail` after installing the plugin and any dependencies. Use your bot’s configured prefix in place of `!`.

Examples

- `!cocktail margarita`
- `!cocktail random`

For development or education, the plugin defaults to the provider’s test key. If your deployment needs its own key, save it in a file readable by the bot and configure `supybot.plugins.Cocktail.keyFile` privately. See the [provider guidance](https://www.thecocktaildb.com/api.php).
