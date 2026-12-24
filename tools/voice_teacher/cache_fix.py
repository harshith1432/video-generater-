"""transformers 5.27 hands the decoder's memory over as "cache"; the speech-to-text model only knows "past_key_values".

Without this the model forgets every word it has written and prints nonsense. The downloaded files stay unchanged.
"""


def fix_cache(model) -> None:
    kind = type(model)
    if getattr(kind, "cache_fixed", False):
        return
    old = kind.forward

    def forward(self, input_features=None, attention_mask=None, decoder_input_ids=None, encoder_outputs=None, past_key_values=None, use_cache=None, cache_position=None, labels=None, cache=None, **kwargs):  # fmt: skip
        return old(
            self,
            input_features,
            attention_mask,
            decoder_input_ids,
            encoder_outputs,
            cache if cache is not None else past_key_values,
            use_cache,
            cache_position,
            labels,
            **kwargs,
        )

    kind.forward, kind.cache_fixed = forward, True
