import logging
import os
import time


def load(config, agent, epoch, from_disk=True):
    config = config['ai']
    if not config['enabled']:
        logging.info("ai disabled")
        return False

    try:
        begin = time.time()

        logging.info("[ai] bootstrapping dependencies ...")

        start = time.time()
        from stable_baselines3 import A2C
        from stable_baselines3.common.vec_env import DummyVecEnv
        logging.debug("[ai] stable-baselines3 imported in %.2fs" % (time.time() - start))

        start = time.time()
        from pwnagotchi.ai.gym import Environment
        logging.debug("[ai] environment imported in %.2fs" % (time.time() - start))

        import torch.nn as nn

        env = DummyVecEnv([lambda: Environment(agent, epoch)])
        params = config['params']

        model_params = {
            'learning_rate': params.get('learning_rate', 0.001),
            'n_steps': params.get('n_steps', 1),
            'gamma': params.get('gamma', 0.99),
            'vf_coef': params.get('vf_coef', 0.25),
            'ent_coef': params.get('ent_coef', 0.01),
            'max_grad_norm': params.get('max_grad_norm', 0.5),
            'policy_kwargs': {
                'net_arch': [64, 64],
                'activation_fn': nn.Tanh,
            },
            'verbose': 0,
            'device': 'cpu',
        }

        if from_disk and os.path.exists(config['path']):
            try:
                a2c = A2C.load(config['path'], env=env, device='cpu')
            except Exception as e:
                logging.warning("[ai] could not load %s (%s), starting a new brain", config['path'], e)
                a2c = A2C('MlpPolicy', env, **model_params)
        else:
            a2c = A2C('MlpPolicy', env, **model_params)

        logging.info("[ai] model ready in %.2fs", time.time() - begin)
        return a2c
    except Exception as e:
        logging.exception("error while starting AI (%s)", e)

    logging.warning("[ai] AI not loaded!")
    return False
