import logging
import os
import time


A2C_PARAMS = (
    'learning_rate',
    'gamma',
    'n_steps',
    'vf_coef',
    'ent_coef',
    'max_grad_norm',
    'features_dim',
    'lstm_dim',
    'seed',
)


def load(config, agent, epoch, from_disk=True):
    config = config['ai']
    if not config['enabled']:
        logging.info("ai disabled")
        return False

    try:
        begin = time.time()

        logging.info("[ai] bootstrapping dependencies ...")

        start = time.time()
        from pwnagotchi.ai.a2c import A2C
        logging.debug("[ai] PyTorch A2C imported in %.2fs" % (time.time() - start))

        start = time.time()
        from pwnagotchi.ai.gym import Environment
        logging.debug("[ai] environment imported in %.2fs" % (time.time() - start))

        env = Environment(agent, epoch)
        params = {name: config['params'][name] for name in A2C_PARAMS if name in config['params']}

        if from_disk and os.path.exists(config['path']):
            try:
                a2c = A2C.load(config['path'], env)
            except Exception as e:
                logging.warning("[ai] could not load %s (%s), starting a new brain", config['path'], e)
                a2c = A2C(env, **params)
        else:
            a2c = A2C(env, **params)

        logging.info("[ai] model ready in %.2fs", time.time() - begin)
        return a2c
    except Exception as e:
        logging.exception("error while starting AI (%s)", e)

    logging.warning("[ai] AI not loaded!")
    return False
