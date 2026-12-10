"""Turn the config Strata's setup wrote for the plain Tyne model into the serving config.

Pure function of its inputs (no disk access), so tests can check it exactly.
The serving config points at the LoRA-merged trunk and its pack, and carries the tuning in
strata/settings.json. Two things that are easy to get wrong, both seen on this engine build:
  - "drafting": "off" or "mtp": false makes the server strip --mtp from the engine arguments;
  - the config key "qwen4_mtp" is ignored for a custom model name, so --mtp must be in "args".
"""
import copy


def _set_flag(args, flag, value):
    if flag in args:
        args[args.index(flag)+1] = value
    else:
        args.extend([flag, value])


def render(base, layout, settings, custom_bytes, head_sha256):
    m = layout.manifest
    cfg = copy.deepcopy(base)
    merged, pack = str(layout.merged_trunk), str(layout.pack)
    for key in ('args', 'args_written'):
        # --ple-gguf is the second model shard, read at run time: take it from the models folder in use now,
        # not from where it was when setup ran, so moving the models folder only needs the config step again.
        for flag, value in (('--pack', pack), ('--native', merged), ('--native-dense-gguf', merged), ('--ple-gguf', str(layout.shard2))):
            _set_flag(cfg[key], flag, value)
    args = cfg['args']
    _set_flag(args, '--vram-reserve-mib', str(settings['vram_reserve_mib']))
    _set_flag(args, '--max-context', str(settings['context']))
    for flag in ('--mtp', '--conversation-cache-min-free-mib'):
        if flag in args:
            i = args.index(flag)
            del args[i:i+2]
    if settings['mtp']:
        _set_flag(args, '--spec', str(settings['mtp_spec']))
        args.extend(['--mtp', str(layout.mtp_rt)])
    args.extend(['--conversation-cache-min-free-mib', str(settings['conversation_cache_min_free_mib'])])
    cfg.update(
        tokenizer=str(layout.pack/'tokenizer'),
        model_name=m['serve']['model_name'],
        display_name=m['serve']['display_name'],
        log=str(layout.engine_log),
        port=settings['port'],
        host=settings['host'],
        drafting='mtp' if settings['mtp'] else 'off',
        mtp=bool(settings['mtp']),
        effort=settings['reasoning_effort'],
        thinking=settings['thinking'],
        own_gguf_dir=str(layout.merged_dir),
        custom_bytes=custom_bytes,
        custom_source=str(layout.merged_dir),
    )
    cfg['own_gguf_files'] = dict(cfg['own_gguf_files'], shard1=merged, shard2=str(layout.shard2))
    cfg['merged_adapter'] = {
        'path': str(layout.adapter), 'scale': m['merge']['scale'], 'rank': m['merge']['rank'], 'target': m['merge']['target'],
        'format': 'Q8_0 merged output head; remaining base tensors unchanged', 'head_sha256': head_sha256,
    }
    # A well-formed call of a tool name the request did not declare: 'text' (Strata's default) returns it as the text
    # the model wrote, which a client reads as a finished answer; 'call' hands it to the client, which answers the
    # model with an unknown-tool error and goes on. Written only when it is not Strata's default.
    cfg.pop('undeclared_tool_calls', None)
    if settings['undeclared_tool_calls'] == 'call':
        cfg['undeclared_tool_calls'] = 'call'
    cfg.pop('parallel', None)
    if settings['slots'] > 1:
        cfg['parallel'] = settings['slots']
    return cfg
