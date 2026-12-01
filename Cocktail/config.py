from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin("Cocktail", True)


Cocktail = conf.registerPlugin("Cocktail")
conf.registerGlobalValue(
    Cocktail, "keyFile",
    registry.String("", "Path to a local file containing a TheCocktailDB API key. Empty uses development key 1."),
)
