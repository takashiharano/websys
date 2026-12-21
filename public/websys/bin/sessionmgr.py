#==============================================================================
# Session Manager
# Copyright 2020 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import websysconf
import util
import websys
import logger
import common
import usermgr

USER_ROOT_PATH = websysconf.USER_ROOT_PATH
ANONYMOUS_SESSION_PERIOD_SEC = websysconf.ANONYMOUS_SESSION_PERIOD_SEC
SESSION_TIMEOUT_SEC = websysconf.SESSION_TIMEOUT_SEC
MAX_UI_SESSIONS_PER_USER = websysconf.MAX_UI_SESSIONS_PER_USER
MAX_TOKEN_SESSIONS_PER_USER = websysconf.MAX_TOKEN_SESSIONS_PER_USER
MIN_FILE_UPDATE_INTERVAL_SEC = 0.25

SESSION_DATA_STRUCT = [
    {'name': 'sid'},
    {'name': 'uid'},
    {'name': 'time', 'type': 'float'},
    {'name': 'tz'},
    {'name': 'tzname'},
    {'name': 'addr'},
    {'name': 'host'},
    {'name': 'ua'},
    {'name': 'lang'},
    {'name': 'screen'},
    {'name': 'zoom'},
    {'name': 'c_time', 'type': 'float'},
    {'name': 'c_tz'},
    {'name': 'c_tzname'},
    {'name': 'c_addr'},
    {'name': 'c_host'},
    {'name': 'c_ua'},
    {'name': 'app_id'},
    {'name': 'tokens'}
]

current_session_info = None

#------------------------------------------------------------------------------
# Get sessions file path
#------------------------------------------------------------------------------
def get_sessions_file_path(uid):
    path = USER_ROOT_PATH + '/' + uid + '/sessions.tsv'
    return path

#------------------------------------------------------------------------------
# Get all sessions info
#------------------------------------------------------------------------------
def get_all_sessions_info(clear_expired=False, now=None):
    return load_all_sessions_info_from_file(clear_expired, now)

def get_user_sessions(uid):
    path = get_sessions_file_path(uid)
    tsv_text_list = util.read_text_file_as_list(path)
    try:
        sessions = {}
        for i in range(len(tsv_text_list)):
            line = tsv_text_list[i]
            if line != '' and not util.is_comment(line, '#'):
                result = common.parse_tsv_field_values(line, SESSION_DATA_STRUCT, path)
                data = result['values']
                data['tokens'] = util.from_json(data['tokens'])
                sid = data['sid']
                sessions[sid] = data
    except Exception as e:
        logger.write_system_log('ERROR', uid, 'sessionmgr.get_user_sessions(): ' + str(e))
        sessions = None

    return sessions

#------------------------------------------------------------------------------
# Get session info
#------------------------------------------------------------------------------
# {
#   "sid": "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
#   "uid": "root",
#   "time": 1234567890.123456,
#   "tz": "+0900",
#   "addr": "::1",
#   "host": "hostname",
#   "ua": "Mozilla/5.0",
#   "c_time": 1234567890.123456,
#   "c_tz": "+0900",
#   "c_addr": "::1",
#   "c_host": "hostname",
#   "c_ua": "Mozilla/5.0"
# }
#
# Returns None if the session does not exist.
def get_session_info(sid):
    session = None
    user_dirs = util.list_dirs(USER_ROOT_PATH)
    for i in range(len(user_dirs)):
        uid = user_dirs[i]
        user_sessions = get_user_sessions(uid)
        if user_sessions is not None:
            if sid in user_sessions:
                session = user_sessions[sid]
                break
    return session

#------------------------------------------------------------------------------
# Get current session info
#------------------------------------------------------------------------------
def get_current_session_info_from_global():
    global current_session_info
    return current_session_info

#------------------------------------------------------------------------------
# Set current session info
#------------------------------------------------------------------------------
def set_current_session_info_to_global(info):
    global current_session_info
    current_session_info = info

#------------------------------------------------------------------------------
# Get current session id
# Returns id or None
#------------------------------------------------------------------------------
def get_current_session_id():
    session_id = None
    session_info = get_current_session_info_from_global()
    if session_info is not None:
        session_id = session_info['sid']
    return session_id

#------------------------------------------------------------------------------
# Get user info from session id
#------------------------------------------------------------------------------
def get_user_info_from_sid(sid):
    session_info = get_session_info(sid)
    if session_info is None:
        return None

    uid = session_info['uid']
    user_info = usermgr.get_user_info(uid)

    return user_info

#------------------------------------------------------------------------------
# Get session timeout value
#------------------------------------------------------------------------------
def get_session_timeout_value():
    return SESSION_TIMEOUT_SEC

def get_anonymous_session_period_sec():
    return ANONYMOUS_SESSION_PERIOD_SEC

#------------------------------------------------------------------------------
# Create and register new session info
#------------------------------------------------------------------------------
def create_and_register_session_info(uid, host, api_login=False):
    now = util.get_timestamp()
    new_session_info = create_new_session_info(uid, now, host, api_login)
    tokens = issue_tokens(new_session_info, now) if api_login else None
    append_session_info_to_session_file(uid, new_session_info)

    # {
    #   'session_info': {
    #     'sid': 't_...',
    #     'uid': 'user01',
    #     'time': 1796432400,
    #     ...
    #     'tokens': {
    #       'access': {...},
    #       'refresh': [...]
    #     }
    #   },
    #   'issued_tokens': {
    #     'access_token': '...',
    #     'refresh_token': '...'
    #   }
    # }
    session_bundle = {
        'session_info': new_session_info,
        'issued_tokens': tokens
    }

    return session_bundle

#------------------------------------------------------------------------------
# Create session info
#------------------------------------------------------------------------------
def create_new_session_info(uid, now, host, api_login=False):
    sid = generate_session_id(uid)

    if api_login:
        sid = 't_' + sid

    new_session = build_session_info(sid, uid, now, host)
    return new_session

#------------------------------------------------------------------------------
def build_token(now, uid, sid, token_type, validity_sec):
    now = int(now)
    exp = now + validity_sec
    r1 = util.generate_uuid()
    r2 = util.generate_uuid()
    jti = util.get_hash_string(r1 + r2, 'SHA-256')
    audience = 'api' if token_type == 'access_token' else 'auth'

    # RFC 7519 Section 4.1: registered claims (reference, non-JWT format)
    token_data = {
        'iss': 'websys',
        'sub': uid,
        'aud': audience,
        'typ': token_type,
        'exp': exp,
        'nbf': now,
        'iat': now,
        'jti': jti,
        'sid': sid
    }

    token_json = util.to_json(token_data)
    token_value = util.encode_base64(token_json)

    token_info = {
        'hash': util.get_hash_string(token_value, 'SHA-256'),
        'iat': now,
        'exp': exp
    }

    token = {
        'value': token_value,
        'info': token_info
    }

    return token

#------------------------------------------------------------------------------
def issue_tokens(session, now):
    uid = session['uid']
    sid = session['sid']

    access_token = build_token(now, uid, sid, 'access_token', websysconf.ACCESS_TOKEN_VALIDITY_SEC)
    refresh_token = build_token(now, uid, sid, 'refresh_token', websysconf.REFRESH_TOKEN_VALIDITY_SEC)

    access_info = access_token['info']
    refresh_info = refresh_token['info']

    token_info = session.get('tokens')
    history = [] if token_info is None else token_info['refresh']
    if history:
        history[-1]['used'] = True
    refresh_info['used'] = False
    history.append(refresh_info)
    max_history = max(1, websysconf.MAX_REFRESH_TOKEN_HISTORY)
    session['tokens'] = {
        'access': access_info,
        'refresh': history[-max_history:]
    }

    issued_tokens = {
        'access_token': access_token['value'],
        'refresh_token': refresh_token['value']
    }

    return issued_tokens

#------------------------------------------------------------------------------
def find_token(token, token_type=None, sessions=None):
    try:
        token_json = util.decode_base64(token, validate=True)
        token_data = util.from_json(token_json)
        sid = token_data['sid']
        typ = token_data['typ']
    except (ValueError, KeyError, TypeError):
        return None

    if util.typename(sid) != 'str' or not sid.startswith('t_'):
        return None

    if token_type is not None and typ != token_type:
        return None

    session = get_session_info(sid) if sessions is None else sessions.get(sid)
    if session is None or session.get('tokens') is None:
        return None

    tokens = session['tokens']
    if typ == 'access_token':
        entries = [tokens['access']]
    elif typ == 'refresh_token':
        entries = tokens['refresh']
    else:
        return None

    token_entry = None
    token_hash = util.get_hash_string(token, 'SHA-256')
    for entry in entries:
        if entry['hash'] == token_hash:
            token_entry = {
                'session_info': session,
                'token_info': entry
            }
            break

    return token_entry

#------------------------------------------------------------------------------
def rotate_tokens(session, now):
    uid = session['uid']
    sessions = get_user_sessions(uid)
    if sessions is None or session['sid'] not in sessions:
        raise Exception('FAILED')

    issued_tokens = issue_tokens(session, now)
    sessions[session['sid']] = session
    save_user_sessions(uid, sessions)
    return issued_tokens

#------------------------------------------------------------------------------
def get_public_session_info(session):
    if session is None:
        return None
    info = session.copy()
    info.pop('tokens', None)
    return info

#------------------------------------------------------------------------------
def build_session_info(sid, uid, now, host):
    addr = websys.get_ip_addr()
    useragent = websys.get_user_agent()

    tz = websys.get_request_param('_tz', '')
    tzname = websys.get_request_param('_tzname', '')
    screen = websys.get_request_param('_screen', '')
    zoom = websys.get_request_param('_zoom', '')

    lang = os.environ.get('HTTP_ACCEPT_LANGUAGE', '')
    lang = util.replace(lang, ';q=[^,]+', '')

    session_info = {
        'sid': sid,
        'uid': uid,
        'time': now,
        'tz': tz,
        'tzname': tzname,
        'addr': addr,
        'host': host,
        'ua': useragent,
        'lang': lang,
        'screen': screen,
        'zoom': zoom,
        'c_time': now,
        'c_tz': tz,
        'c_tzname': tzname,
        'c_addr': addr,
        'c_host': host,
        'c_ua': useragent
    }

    return session_info

#------------------------------------------------------------------------------
# Append session info to session file
#------------------------------------------------------------------------------
def append_session_info_to_session_file(uid, session_info):
    sessions = get_user_sessions(uid)

    if sessions is None:
        sessions = {}
    else:
        sessions = clear_expired_sessions(uid, sessions, session_info['time'])

    sid = session_info['sid']
    ui_session = is_ui_session(sid)
    max_sessions = MAX_UI_SESSIONS_PER_USER if ui_session else MAX_TOKEN_SESSIONS_PER_USER
    sessions = _trim_sessions(sessions, max_sessions - 1, ui_session)

    sessions[sid] = session_info
    save_user_sessions(uid, sessions)

def _trim_sessions(sessions, num_of_sessions, ui_session):
    session_ids = []
    for sid in sessions:
        if is_ui_session(sid) == ui_session:
            session_ids.append(sid)

    session_ids.sort(key=lambda sid: sessions[sid]['time'], reverse=True)

    trimmed_sessions = sessions.copy()
    for sid in session_ids[num_of_sessions:]:
        session = trimmed_sessions.pop(sid)
        write_logout_log(session, 'EXCEED_MAX')

    return trimmed_sessions

def is_ui_session(sid):
    return util.match(sid, r'\A[0-9a-f]+\Z')

#------------------------------------------------------------------------------
# Generate session id
#------------------------------------------------------------------------------
def generate_session_id(uid):
    is_anonymous = False
    if uid is None:
        is_anonymous = True
        uid = util.random_string(16)
    r = util.generate_uuid()
    timestamp = util.get_unixtime_millis()
    input = str(timestamp) + '_' + uid + '_' + r
    sid = util.get_hash_string(input, websysconf.HASH_ALGORITHM)
    if is_anonymous:
        sid = 'x_' + sid
    return sid

#------------------------------------------------------------------------------
# Update last access info
#------------------------------------------------------------------------------
def update_last_access_info(uid, sid, app_id, host):
    now = util.get_timestamp()
    addr = websys.get_ip_addr()
    useragent = websys.get_user_agent()

    tz = websys.get_request_param('_tz', None)
    tzname = websys.get_request_param('_tzname', None)
    screen = websys.get_request_param('_screen', None)
    zoom = websys.get_request_param('_zoom', None)

    lang = os.environ.get('HTTP_ACCEPT_LANGUAGE', '')
    lang = util.replace(lang, ';q=[^,]+', '')

    session = update_session_info_in_session_file(uid, sid, now, addr, host, useragent, tz, tzname, lang, screen, zoom, app_id)
    return session

#------------------------------------------------------------------------------
# Update session info
#------------------------------------------------------------------------------
def update_session_info_in_session_file(uid, sid, timestamp, addr=None, host=None, ua=None, tz=None, tzname=None, lang=None, screen=None, zoom=None, app_id=None):
    sessions = get_user_sessions(uid)

    if sessions is None:
        return None

    if not sid in sessions:
        return None

    session = sessions[sid]
    uid = session['uid']

    prev_time = session['time']
    session['time'] = timestamp

    if tz is not None:
        session['tz'] = tz

    if tzname is not None:
        session['tzname'] = tzname

    if addr is not None:
        session['addr'] = addr

    if host is not None:
        session['host'] = host

    if ua is not None:
        session['ua'] = ua

    if lang is not None:
        session['lang'] = lang

    if screen is not None:
        session['screen'] = screen

    if zoom is not None:
        session['zoom'] = zoom

    if app_id is not None:
        session['app_id'] = app_id

    elapsed = timestamp - prev_time
    if elapsed > MIN_FILE_UPDATE_INTERVAL_SEC:
        save_user_sessions(uid, sessions)
        usermgr.update_user_status_info(uid, 'last_access', timestamp)

        info = 'APPID=' + app_id
        write_user_timeline_log(uid, sid, timestamp, info)

    return session

#------------------------------------------------------------------------------
def get_user_timeline_log_file_path(uid):
    return USER_ROOT_PATH + '/' + uid + '/timeline.log'

def get_user_timeline_log(uid):
    logs = load_user_timeline_log(uid)
    return logs

def load_user_timeline_log(uid):
    path = get_user_timeline_log_file_path(uid)
    logs = util.read_text_file_as_list(path)
    return logs

def write_user_timeline_log(uid, sid, timestamp, info=None):
    TIME_SLOT_MIN = 15
    REPLACE_INTERVAL_SEC = 60
    MAX_LOG_LINES = 1000

    logs = load_user_timeline_log(uid)

    rb = util.RingBuffer(MAX_LOG_LINES)
    for i in range(len(logs)):
        rb.add(logs[i])

    time_slot_sec = TIME_SLOT_MIN * 60
    current_slot = int(timestamp / time_slot_sec)

    for i in range(rb.size):
        line = rb.get_reversed(i)
        values = get_timeline_log_field_values(line)

        if values['sid'] == sid:
            log_time = values['time']
            log_slot = int(log_time / time_slot_sec)

            if current_slot == log_slot:
                prev_info = values['info']

                # LOGIN has priority over other timeline info
                if prev_info == 'LOGIN':
                    return

                replace = False

                if info == 'LOGIN':
                    replace = True
                elif info is not None and info.startswith('APPID='):
                    is_path = info.startswith('APPID=path:')
                    prev_is_appid = prev_info is not None and prev_info.startswith('APPID=')
                    prev_is_path = prev_info is not None and prev_info.startswith('APPID=path:')

                    if not is_path and prev_is_appid:
                        if prev_is_path or timestamp - log_time >= REPLACE_INTERVAL_SEC:
                            replace = True

                if replace:
                    logs = rb.get_all()
                    idx = len(logs) - 1 - i
                    logs[idx] = str(timestamp) + '\t' + sid + '\t' + info
                    path = get_user_timeline_log_file_path(uid)
                    util.write_text_file_from_list(path, logs)

                return

            break

    text = str(timestamp) + '\t' + sid
    if info is not None:
        text += '\t' + info
    rb.add(text)

    logs = rb.get_all()
    path = get_user_timeline_log_file_path(uid)
    util.write_text_file_from_list(path, logs)

def get_timeline_log_field_values(line):
    values = {'time': 0, 'sid': '', 'info': None}
    try:
        wk = line.split('\t')
        values['time'] = float(wk[0])
        values['sid'] = wk[1]
        if len(wk) >= 3:
            values['info'] = wk[2]
    except:
        pass
    return values

#------------------------------------------------------------------------------
# Clear session
#------------------------------------------------------------------------------
def clear_session(sid, renew=False, status=None):
    session = get_session_info(sid)
    if session is None:
        return None

    uid = session['uid']

    user_sessions = get_user_sessions(uid)

    if user_sessions is not None:
        session = user_sessions.pop(sid, None)
        if status is None:
            status = 'RENEW' if renew else 'OK'
        write_logout_log(session, status)
        save_user_sessions(uid, user_sessions)

    if get_current_session_id() == sid:
        set_current_session_info_to_global(None)

    return session

#------------------------------------------------------------------------------
def write_logout_log(session, status='OK'):
    uid = session['uid']
    sid = session['sid']
    addr = '-'
    host = '-'
    ua = ''

    if 'ua' in session:
        ua = session['ua']

    if status == 'OK':
        addr = session['addr']
        host = session['host']

    logger.write_status_log('LOGOUT', status, uid, addr, host, ua, sid)

#------------------------------------------------------------------------------
# Clear expired sessions
#------------------------------------------------------------------------------
def clear_all_expired_sessions():
    now = util.get_timestamp()
    user_dirs = util.list_dirs(USER_ROOT_PATH)
    for i in range(len(user_dirs)):
        uid = user_dirs[i]
        try:
            user_sessions = get_user_sessions(uid)
            clear_expired_sessions(uid, user_sessions, now)
        except:
            pass

def clear_expired_sessions(uid, sessions, now):
    if sessions is None:
        return None

    new_sessions = {}
    cleared = False

    for sid in sessions:
        session = sessions[sid]
        if not is_session_expired(session, now):
            new_sessions[sid] = session
        else:
            cleared = True
            write_logout_log(session, 'EXPIRED')

    if cleared:
        save_user_sessions(uid, new_sessions)
        sessions = new_sessions

    return sessions

def is_session_expired(session, now):
    sid = session['sid']

    if is_ui_session(sid):
        last_access_time = session['time']
        expired = round(now - last_access_time) > SESSION_TIMEOUT_SEC
    else:
        tokens = session.get('tokens')
        if tokens is None:
            expired = True
        else:
            access_exp = tokens['access']['exp']
            refresh_exp = tokens['refresh'][-1]['exp']
            session_exp = max(access_exp, refresh_exp)
            expired = now >= session_exp

    return expired

#------------------------------------------------------------------------------
# Clear user sessions
#------------------------------------------------------------------------------
def clear_user_sessions(uid, except_sid=None):
    user_sessions = get_user_sessions(uid)
    if user_sessions is None:
        return 0

    if except_sid is not None and except_sid in user_sessions:
        count = len(user_sessions) - 1
        if count > 0:
            save_user_sessions(uid, {except_sid: user_sessions[except_sid]})
    else:
        count = len(user_sessions)
        save_user_sessions(uid, {})
    return count

#------------------------------------------------------------------------------
def clear_token_sessions(uid):
    sessions = get_user_sessions(uid)
    if sessions is None:
        return

    ui_sessions = {}
    for sid in sessions:
        if is_ui_session(sid):
            ui_sessions[sid] = sessions[sid]
        else:
            write_logout_log(sessions[sid], 'PWD_CHANGED')

    if len(ui_sessions) != len(sessions):
        save_user_sessions(uid, ui_sessions)

#------------------------------------------------------------------------------
# Load all sessions info
#------------------------------------------------------------------------------
def load_all_sessions_info_from_file(clear_expired=False, now=None):
    if clear_expired and now is None:
        now = util.get_timestamp()

    user_dirs = util.list_dirs(USER_ROOT_PATH)
    sessions = {}

    for i in range(len(user_dirs)):
        uid = user_dirs[i]
        try:
            user_sessions = get_user_sessions(uid)
            if clear_expired:
                user_sessions = clear_expired_sessions(uid, user_sessions, now)
        except:
            continue

        if user_sessions is None:
            continue

        for sid in user_sessions:
            session = user_sessions[sid]
            sessions[sid] = session

    return sessions

#------------------------------------------------------------------------------
# Save sessions info
#------------------------------------------------------------------------------
def save_user_sessions(uid, sessions):
    path = get_sessions_file_path(uid)
    if len(sessions) == 0:
        now = util.get_timestamp()
        util.delete_file(path)
        usermgr.update_user_status_info(uid, 'last_logout', now)
    else:
        records = {}
        for sid in sessions:
            record = sessions[sid].copy()
            tokens = record.get('tokens')
            record['tokens'] = util.to_json(tokens) if tokens is not None else ''
            records[sid] = record
        common.save_to_tsv_file(path, records, SESSION_DATA_STRUCT)
