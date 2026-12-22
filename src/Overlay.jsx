import { useEffect, useState } from 'react';

const defaultState = {
  p1: { name: 'Player 1', score: 0, ballType: null },
  p2: { name: 'Player 2', score: 0, ballType: null },
  centerText: 'VS',
  visible: true,
};

function toOverlayState(payload) {
  if (
    !payload ||
    typeof payload.name1 !== 'string' ||
    typeof payload.name2 !== 'string' ||
    !Number.isInteger(payload.balls1) ||
    !Number.isInteger(payload.balls2) ||
    typeof payload.visible !== 'boolean'
  ) {
    throw new Error('Received invalid scoreboard state');
  }

  return {
    p1: { name: payload.name1, score: payload.balls1, ballType: null },
    p2: { name: payload.name2, score: payload.balls2, ballType: null },
    centerText: 'VS',
    visible: payload.visible,
  };
}

function BallIcon({ type }) {
  if (!type) return null;

  const isFull = type === 'full';
  return (
    <span
      data-testid="ball-icon"
      title={isFull ? 'Full' : 'Half'}
      className="inline-block w-6 h-6 rounded-full border-2 border-white shrink-0"
      style={{
        background: isFull
          ? '#ff0909'
          : 'linear-gradient(to bottom, white 20%, #ff0909 20%, #ff0909 80%, white 80%)',
        boxShadow: '1px 1px 4px rgba(0,0,0,0.8)',
      }}
    />
  );
}

function PlayerPanel({ player, align }) {
  const isLeft = align === 'left';

  return (
    <div className={`flex-1 flex ${isLeft ? 'flex-row' : 'flex-row-reverse'} items-end gap-4 px-6 py-4`}>
      {/* Score block */}
      <div className={`flex flex-col ${isLeft ? 'items-start' : 'items-end'} leading-none`}>
        <span
          className="text-7xl font-black tabular-nums"
          style={{ textShadow: '2px 2px 8px rgba(0,0,0,0.9)' }}
        >
          {player.score}
        </span>
        <div className={`flex items-center gap-2 mt-1 ${isLeft ? '' : 'flex-row-reverse'}`}>
          <span
            className="text-2xl font-bold uppercase tracking-widest"
            style={{ textShadow: '1px 1px 6px rgba(0,0,0,0.9)' }}
          >
            {player.name}
          </span>
          <BallIcon type={player.ballType} />
        </div>
      </div>
    </div>
  );
}

export default function Overlay() {
  const [state, setState] = useState(defaultState);

  useEffect(() => {
    let active = true;
    let reconnectTimer;
    let reconnectDelay = 500;
    let socket;

    function connect() {
      if (!active) return;
      const url = new URL('/ws', window.location.href);
      url.port = '8765';
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
      socket = new WebSocket(url);
      socket.onopen = () => {
        reconnectDelay = 500;
      };
      socket.onmessage = (event) => {
        try {
          setState(toOverlayState(JSON.parse(event.data)));
        } catch (error) {
          console.error('Unable to apply scoreboard update:', error);
        }
      };
      socket.onerror = () => socket.close();
      socket.onclose = () => {
        if (!active) return;
        reconnectTimer = window.setTimeout(connect, reconnectDelay);
        reconnectDelay = Math.min(reconnectDelay * 2, 5000);
      };
    }

    connect();
    return () => {
      active = false;
      window.clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, []);

  return (
    <div
      className="fixed bottom-0 left-0 w-full flex text-white pointer-events-none"
      style={{ display: state.visible ? undefined : 'none' }}
    >
      <PlayerPanel player={state.p1} align="left" />

      {/* Center divider */}
      <div className="flex items-end pb-4 px-2">
        <span
          className="text-4xl font-black opacity-60"
          style={{ textShadow: '1px 1px 4px rgba(0,0,0,0.9)' }}
        >
          {state.centerText}
        </span>
      </div>

      <PlayerPanel player={state.p2} align="right" />
    </div>
  );
}
