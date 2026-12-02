import logging
import os

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.distributions import Categorical


class MlpLstmPolicy(nn.Module):
    """Small MLP + LSTM actor-critic network.

    This replaces the TensorFlow 1.x stable-baselines policy so that the AI can
    run on modern Python and on aarch64 systems where TensorFlow 1.x wheels do
    not exist.
    """

    def __init__(self, observation_size, action_sizes, features_dim=64, lstm_dim=128):
        super(MlpLstmPolicy, self).__init__()
        self.observation_size = int(observation_size)
        self.action_sizes = list(action_sizes)
        self.features_dim = int(features_dim)
        self.lstm_dim = int(lstm_dim)

        self.features = nn.Sequential(
            nn.Linear(self.observation_size, self.features_dim),
            nn.Tanh(),
            nn.Linear(self.features_dim, self.features_dim),
            nn.Tanh(),
        )
        self.lstm = nn.LSTM(self.features_dim, self.lstm_dim)
        self.actor = nn.Linear(self.lstm_dim, sum(self.action_sizes))
        self.critic = nn.Linear(self.lstm_dim, 1)

        for module in (self.features[0], self.features[2], self.actor, self.critic):
            nn.init.orthogonal_(module.weight, gain=np.sqrt(2))
            nn.init.constant_(module.bias, 0.0)
        nn.init.orthogonal_(self.actor.weight, gain=0.01)

    def initial_state(self, batch_size=1):
        zeros = torch.zeros(1, batch_size, self.lstm_dim)
        return zeros, zeros

    def forward(self, observations, state=None):
        # observations: (batch, observation_size)
        if observations.dim() == 1:
            observations = observations.unsqueeze(0)
        if state is None:
            state = self.initial_state(observations.shape[0])
        state = (state[0].to(observations.device), state[1].to(observations.device))

        features = self.features(observations)
        output, state = self.lstm(features.unsqueeze(0), state)
        output = output.squeeze(0)

        logits = self.actor(output)
        value = self.critic(output).squeeze(-1)
        return logits, value, state


def _split_logits(logits, action_sizes):
    return torch.split(logits, action_sizes, dim=-1)


def _sample_actions(logits, action_sizes, deterministic=False):
    actions = []
    log_probs = []
    entropies = []
    for logit in _split_logits(logits, action_sizes):
        distribution = Categorical(logits=logit)
        action = distribution.mode if deterministic else distribution.sample()
        actions.append(action)
        log_probs.append(distribution.log_prob(action))
        entropies.append(distribution.entropy())

    return torch.stack(actions, dim=-1), sum(log_probs), sum(entropies)


def _as_observation(observation, size):
    observation = np.asarray(observation, dtype=np.float32).reshape(-1)
    if observation.size != size:
        raise ValueError("expected observation of size %d, got %d" % (size, observation.size))
    return torch.from_numpy(observation)


class A2C(object):
    """A small recurrent A2C implementation with a stable-baselines-like API."""

    def __init__(self, env, policy='MlpLstmPolicy', observation_size=None, action_sizes=None,
                 learning_rate=0.0007, gamma=0.99, n_steps=1, vf_coef=0.25, ent_coef=0.01,
                 max_grad_norm=0.5, features_dim=64, lstm_dim=128, seed=None, **_ignored):
        self.env = env
        self.observation_size = int(observation_size or env.observation_size)
        self.action_sizes = list(action_sizes or env.action_sizes)
        self.learning_rate = float(learning_rate)
        self.gamma = float(gamma)
        self.n_steps = max(1, int(n_steps))
        self.vf_coef = float(vf_coef)
        self.ent_coef = float(ent_coef)
        self.max_grad_norm = float(max_grad_norm)
        self.features_dim = int(features_dim)
        self.lstm_dim = int(lstm_dim)

        if seed is not None:
            torch.manual_seed(int(seed))

        self.device = torch.device('cpu')
        # Leave at least half of the Zero 2 W cores for bettercap and the UI.
        try:
            torch.set_num_threads(max(1, min(2, os.cpu_count() or 1)))
        except Exception:
            pass
        self.policy = MlpLstmPolicy(
            self.observation_size,
            self.action_sizes,
            features_dim=self.features_dim,
            lstm_dim=self.lstm_dim,
        ).to(self.device)
        self.optimizer = torch.optim.Adam(self.policy.parameters(), lr=self.learning_rate)
        self._hidden = None

    def reset(self):
        self._hidden = None

    def _forward(self, observation, hidden=None):
        observation = _as_observation(observation, self.observation_size).unsqueeze(0).to(self.device)
        return self.policy(observation, hidden)

    def predict(self, observation, state=None, deterministic=False):
        with torch.no_grad():
            logits, _, hidden = self._forward(observation, state if state is not None else self._hidden)
            actions, _, _ = _sample_actions(logits, self.action_sizes, deterministic=deterministic)
        self._hidden = hidden
        return actions[0].cpu().numpy(), hidden

    def _update(self, transitions):
        returns = []
        next_return = None
        for transition in reversed(transitions):
            if transition['done']:
                next_return = 0.0
            elif next_return is None:
                next_return = transition['next_value']

            target = transition['reward'] + self.gamma * next_return
            target = torch.as_tensor(target, dtype=torch.float32, device=transition['value'].device)
            returns.append(target)
            next_return = target

        returns.reverse()

        policy_loss = 0.0
        value_loss = 0.0
        entropy_loss = 0.0
        for transition, target in zip(transitions, returns):
            advantage = target - transition['value']
            policy_loss = policy_loss - (transition['log_prob'] * advantage.detach())
            value_loss = value_loss + F.mse_loss(transition['value'], target)
            entropy_loss = entropy_loss - transition['entropy']

        count = float(len(transitions))
        policy_loss = policy_loss / count
        value_loss = value_loss / count
        entropy_loss = entropy_loss / count

        loss = policy_loss + self.vf_coef * value_loss + self.ent_coef * entropy_loss

        self.optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
        self.optimizer.step()

        return {
            'loss': float(loss.item()),
            'policy_loss': float(policy_loss.item()),
            'value_loss': float(value_loss.item()),
            'entropy': float(-entropy_loss.item()),
        }

    def learn(self, total_timesteps, callback=None, log_interval=None):
        observation = self.env.reset()
        self.reset()
        hidden = None
        transitions = []
        steps = 0

        while steps < total_timesteps:
            logits, value, next_hidden = self._forward(observation, hidden)
            actions, log_probs, entropies = _sample_actions(logits, self.action_sizes)

            next_observation, reward, done, _ = self.env.step(actions[0].cpu().numpy())

            with torch.no_grad():
                _, next_value, _ = self._forward(next_observation, next_hidden)

            transitions.append({
                'reward': float(reward),
                'value': value.reshape(-1)[0],
                'next_value': float(next_value.reshape(-1)[0]),
                'log_prob': log_probs.sum(),
                'entropy': entropies.sum(),
                'done': bool(done),
            })

            steps += 1
            hidden = next_hidden

            if done:
                observation = self.env.reset()
                hidden = None
                self.reset()

            if len(transitions) >= self.n_steps or done or steps >= total_timesteps:
                stats = self._update(transitions)
                transitions = []
                if hidden is not None:
                    hidden = (hidden[0].detach(), hidden[1].detach())
                if callback is not None:
                    callback(stats, None)

        self.reset()
        return self

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)

        torch.save({
            'format': 'pwnagotchi-pytorch-a2c',
            'version': 1,
            'state_dict': self.policy.state_dict(),
            'observation_size': self.observation_size,
            'action_sizes': self.action_sizes,
            'features_dim': self.features_dim,
            'lstm_dim': self.lstm_dim,
            'learning_rate': self.learning_rate,
            'gamma': self.gamma,
            'n_steps': self.n_steps,
            'vf_coef': self.vf_coef,
            'ent_coef': self.ent_coef,
            'max_grad_norm': self.max_grad_norm,
        }, path)

    @classmethod
    def load(cls, path, env):
        try:
            data = torch.load(path, map_location='cpu', weights_only=True)
        except TypeError:
            data = torch.load(path, map_location='cpu')

        if not isinstance(data, dict) or data.get('format') != 'pwnagotchi-pytorch-a2c':
            raise ValueError("%s is not a PyTorch A2C model" % path)
        if data.get('observation_size') != env.observation_size or \
                data.get('action_sizes') != list(env.action_sizes):
            raise ValueError("%s was trained for a different interface" % path)

        model = cls(
            env,
            observation_size=data['observation_size'],
            action_sizes=data['action_sizes'],
            features_dim=data.get('features_dim', 64),
            lstm_dim=data.get('lstm_dim', 128),
            learning_rate=data.get('learning_rate', 0.0007),
            gamma=data.get('gamma', 0.99),
            n_steps=data.get('n_steps', 1),
            vf_coef=data.get('vf_coef', 0.25),
            ent_coef=data.get('ent_coef', 0.01),
            max_grad_norm=data.get('max_grad_norm', 0.5),
        )
        model.policy.load_state_dict(data['state_dict'])
        logging.info("[ai] loaded PyTorch model from %s", path)
        return model
