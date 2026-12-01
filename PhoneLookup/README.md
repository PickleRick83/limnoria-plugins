# PhoneLookup

Get basic phone numbering-plan metadata offline. Results arrive by IRC notice.

Load it as the bot owner with `!load PhoneLookup` after installing the plugin and any dependencies. Use your bot’s configured prefix in place of `!`.

Examples

- `!phone GB 020 7946 0958`
- `!phone live +1 202-555-0142`

Install `phonenumbers` in Limnoria’s Python environment before loading the plugin. For pipx, use `pipx inject limnoria phonenumbers`. Live lookup is optional and sends the number to the configured provider. See [PhoneLookup provider setup](https://github.com/PickleRick83/limnoria-plugins#phonelookup).
