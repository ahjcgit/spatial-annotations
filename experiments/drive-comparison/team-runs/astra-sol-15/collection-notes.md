# Collection log

- The two pilot replies occupy their original slots in repeat 1. Subsequent sessions checked the saved settings before skipping completed slots.
- The terminal interrupted collection during repeat 5 after 233 saved replies. A service launch selected an older CLI that rejected a command-line option before inference. Collection resumed with the pilot CLI, version 0.174.0. The run dataset counts saved model replies. The number of in-flight calls that reached the provider at interruption is unknown.
- In repeat 11, the Astra request for `t11` with the original catalog reached the 240-second CLI timeout without a saved answer. The collector retried that slot. Transport attempts without a reply are excluded from performance statistics.
