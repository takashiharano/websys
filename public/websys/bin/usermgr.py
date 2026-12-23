#==============================================================================
# User Manager
# Copyright 2020 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import websysconf
import util
import logger
import common
import sessionmgr

USER_LIST_FILE_PATH = websysconf.DATA_DIR + '/users.tsv'
USER_ROOT_PATH = websysconf.USER_ROOT_PATH

U_FLG_NEED_PW_CHANGE = 1
U_FLG_TEMPORARY_PW = 1 << 1
U_FLG_DISABLED = 1 << 2
U_FLG_INVALID_DATA = 1 << 7

USER_DATA_STRUCT = [
    {'name': 'uid'},
    {'name': 'full_name'},
    {'name': 'native_name'},
    {'name': 'kana_name'},
    {'name': 'localized_name'},
    {'name': 'email'},
    {'name': 'is_admin', 'type': 'bool'},
    {'name': 'groups'},
    {'name': 'privileges'},
    {'name': 'info1'},
    {'name': 'info2'},
    {'name': 'info3'},
    {'name': 'flags', 'type': 'int'},
    {'name': 'memo'},
    {'name': 'created_at', 'type': 'float'},
    {'name': 'created_by'},
    {'name': 'updated_at', 'type': 'float'},
    {'name': 'updated_by'}
]

USER_STATUS_DATA_STRUCT = [
    {'name': 'last_access', 'type': 'float', 'default': 0},
    {'name': 'last_login', 'type': 'float', 'default': 0},
    {'name': 'last_logout', 'type': 'float', 'default': 0},
    {'name': 'pw_changed_at', 'type': 'float', 'default': 0},
    {'name': 'login_failed_count', 'type': 'int', 'default': 0},
    {'name': 'login_failed_time', 'type': 'float', 'default': 0}
]

# User data format
# #uid	full_name	native_name	kana_name	localized_name	email	is_admin	groups	privileges	info1	info2	info3	flags	created_at	created_by	updated_at	updated_by
# admin	Administrator	ADMIN		Admin	admin@example.com	1	g1	p1	Info1	Info2	Info3	0	1721446496.789123	alice	1721446496.789123	bob

# Object structure
# users
# {
#   "root": {
#     "uid": "root",
#     "full_name": "root",
#     "native_name": "root_N",
#     "kana_name": "",
#     "localized_name": "root_L",
#     "email": "user@host",
#     "is_admin": true,
#     "groups": "GROUP1 GROUP2",
#     "privileges": "PRIVILEGE1 PRIVILEGE2",
#     "info1": "Info1",
#     "info2": "Info2",
#     "info3": "Info3",
#     "flags": 0,
#     "memo": "Memo",
#     "created_at": 1667047612.967891,
#     "created_by": "John Doe",
#     "updated_at": 1784954916.927123,
#     "updated_by": "John Doe",
#     "note": "TEXT"
#   },
#   ...
# }

def is_valid_uid(uid):
    return util.match(uid, r'\A[a-zA-Z0-9@._-]+\Z') and not uid.endswith('.')

def get_user_dir_path(uid):
    if util.is_unsafe_path_component(uid):
        raise Exception('INVALID_UID')
    return os.path.join(USER_ROOT_PATH, uid)

# get user info
# Returns None if the user does not exist.
def get_user_info(uid, w_note=False):
    user = None

    users = get_all_user_info()
    if users is not None and uid in users:
        user = users[uid]
        if w_note:
            note_text = get_user_note_text(uid)
            user['note'] = note_text

    return user

# get all user info
def get_all_user_info(extra_info=False):
    users = load_all_users()
    if not extra_info:
        return users

    for uid in users:
        status_info = load_user_status_info(uid)
        users[uid]['status_info'] = status_info

    session_counts = count_sessions_per_user()
    for uid in users:
        if uid in session_counts:
            users[uid]['status_info']['sessions'] = session_counts[uid]
        else:
            users[uid]['status_info']['sessions'] = 0

    return users

def load_all_users():
    users = _load_all_users(USER_LIST_FILE_PATH, USER_DATA_STRUCT)
    return users

#----
def _load_all_users(path, data_fields_def):
    tsv_text_list = util.read_text_file_as_list(path)
    obj = {}
    for i in range(len(tsv_text_list)):
        text_line = tsv_text_list[i]
        if not util.is_comment(text_line, '#'):
            result = common.parse_tsv_field_values(text_line, data_fields_def, path)

            data = result['values']
            if result['status'] == 'OK':
                data['flags'] &= ~U_FLG_INVALID_DATA
            else:
                data['flags'] |= U_FLG_INVALID_DATA

            uid = data['uid']
            obj[uid] = data
    return obj

#------------------------------------------------------------------------------
def count_sessions_per_user():
    session_counts = {}
    sessions = sessionmgr.get_all_sessions_info()
    for sid in sessions:
        session = sessions[sid]
        uid = session['uid']
        if uid in session_counts:
            session_counts[uid] += 1
        else:
            session_counts[uid] = 1
    return session_counts

# Create a user
# pw_hash: HASH(pw + uid)
@common.synchronized
def add_user(uid, pw_hash, full_name=None, native_name=None, kana_name=None, localized_name=None, email=None, is_admin=False, groups='', privileges='', info1='', info2='', info3='', flags=None, memo=None, note=None, operator_full_name=''):
    if not is_valid_uid(uid):
        raise Exception('INVALID_UID')

    now = util.get_timestamp()
    users = get_all_user_info()

    if users is None:
        users = {}
    elif uid in users:
        raise Exception('ALREADY_EXISTS')

    user = create_new_user(now, uid, full_name, native_name, kana_name, localized_name, email, is_admin, groups, privileges, info1, info2, info3, flags, memo, operator_full_name=operator_full_name)

    users[uid] = user
    save_users(users)
    save_user_password_hash(uid, pw_hash)
    create_user_status_info(uid)

    if note is not None:
        save_user_note(uid, note)

    return user

def create_new_user(timestamp, uid, full_name=None, native_name=None, kana_name=None, localized_name=None, email='', is_admin=False, groups='', privileges='', info1='', info2='', info3='', flags=None, memo=None, operator_full_name=''):
    if flags is None:
        u_flags = U_FLG_NEED_PW_CHANGE | U_FLG_TEMPORARY_PW
    else:
        u_flags = parse_int(flags)

    user = {
        'uid': uid,
        'full_name': full_name,
        'native_name': native_name,
        'kana_name': kana_name,
        'localized_name': localized_name,
        'email': email,
        'is_admin': is_admin,
        'groups': groups,
        'privileges': privileges,
        'info1': info1,
        'info2': info2,
        'info3': info3,
        'flags': u_flags,
        'memo': memo,
        'created_at': timestamp,
        'created_by': operator_full_name,
        'updated_at': timestamp,
        'updated_by': operator_full_name
    }

    return user

# Modify a user
@common.synchronized
def modify_user(uid, pw_hash=None, full_name=None, native_name=None, kana_name=None, localized_name=None, email=None, is_admin=None, groups=None, a_group=None, r_group=None, privileges=None, a_privileges=None, r_privileges=None, info1=None, info2=None, info3=None, flags=None, memo=None, note=None, chg_pw=False, operator_full_name=''):
    now = util.get_timestamp()

    users = get_all_user_info()
    if users is None:
        users = {}

    if uid not in users:
        raise Exception('NOT_EXISTS')

    user = users[uid]

    updated = False
    if full_name is not None:
        user['full_name'] = full_name
        updated = True

    if native_name is not None:
        user['native_name'] = native_name
        updated = True

    if kana_name is not None:
        user['kana_name'] = kana_name
        updated = True

    if localized_name is not None:
        user['localized_name'] = localized_name
        updated = True

    if email is not None:
        user['email'] = email
        updated = True

    if is_admin is not None:
        user['is_admin'] = is_admin
        updated = True

    if groups is not None:
        user['groups'] = groups
        updated = True

    if a_group is not None:
        user['groups'] = common.add_item_value(user['groups'], a_group)
        updated = True

    if r_group is not None:
        user['groups'] = common.remove_item_value(user['groups'], r_group)
        updated = True

    if privileges is not None:
        user['privileges'] = privileges
        updated = True

    if a_privileges is not None:
        user['privileges'] = common.add_item_value(user['privileges'], a_privileges)
        updated = True

    if r_privileges is not None:
        user['privileges'] = common.remove_item_value(user['privileges'], r_privileges)
        updated = True

    if info1 is not None:
        user['info1'] = info1
        updated = True

    if info2 is not None:
        user['info2'] = info2
        updated = True

    if info3 is not None:
        user['info3'] = info3
        updated = True

    if flags is not None:
        try:
            u_flags = int(flags)
            user['flags'] = u_flags
            updated = True
        except:
            pass

    if memo is not None:
        user['memo'] = memo
        updated = True

    if note is not None:
        save_user_note(uid, note)
        updated = True

    if pw_hash is not None:
        save_user_password_hash(uid, pw_hash)
        if chg_pw:
            user['flags'] = unset_user_flag(user['flags'], U_FLG_NEED_PW_CHANGE)
            user['flags'] = unset_user_flag(user['flags'], U_FLG_TEMPORARY_PW)
        update_user_status_info(uid, 'pw_changed_at', now)

    if updated:
        user['updated_at'] = now

    user['updated_by'] = operator_full_name

    users[uid] = user
    save_users(users)

    if pw_hash is not None:
        sessionmgr.clear_token_sessions(uid)

    return user

# Delete a user
@common.synchronized
def delete_user(uid):
    users = get_all_user_info()
    if users is None or uid not in users:
        return False
    sessionmgr.clear_user_sessions(uid)
    users.pop(uid)
    save_users(users)
    delete_user_dir(uid)
    return True

# Save Users
def save_users(users):
    common.save_to_tsv_file(USER_LIST_FILE_PATH, users, USER_DATA_STRUCT)

def delete_user_dir(uid):
    path = get_user_dir_path(uid)
    util.rmdir(path, True)

#----------------------------------------------------------
def is_admin(user_info):
    if 'is_admin' in user_info and user_info['is_admin']:
        return True
    return False

#----------------------------------------------------------
# is_member_of
# group_name: case-insensitive
#----------------------------------------------------------
def is_member_of(user_info, group_name):
    if user_info is None:
        return False

    if is_admin(user_info):
        return True

    return common.has_item(user_info, 'groups', group_name)

#----------------------------------------------------------
# has_privilege
# privilege_name: case-insensitive
#----------------------------------------------------------
def has_privilege(user_info, privilege_name):
    if user_info is None:
        return False

    if is_admin(user_info):
        return True

    return common.has_item(user_info, 'privileges', privilege_name)

#------------------------------------------------------------------------------
# Password
#------------------------------------------------------------------------------
def get_user_password_hash_file_path(uid):
    user_dir_path = get_user_dir_path(uid)
    return os.path.join(user_dir_path, 'password.txt')

def get_user_password_hash(uid):
    return load_user_password_hash(uid)

def generate_password_hash_string(src_pw_hash, salt=None, iterations=None):
    if salt is None:
        salt = util.random_bytes(16).hex()

    if iterations is None:
        iterations = websysconf.PASSWORD_HASH_ITERATIONS

    stretched_hash = generate_password_hash(src_pw_hash, salt, iterations)
    data = build_password_hash_string(stretched_hash, salt, iterations)
    return data

def generate_password_hash(src_pw_hash, salt, iterations):
    algorithm = websysconf.HASH_ALGORITHM
    data = (src_pw_hash + salt).encode()

    for i in range(iterations):
        data = util.get_hash_bytes(data, algorithm)

    hash_hex = data.hex()
    return hash_hex

def build_password_hash_string(pw_hash, salt, iterations):
    # hash$salt$N
    data = pw_hash + '$' + salt + '$' + str(iterations)
    return data

def verify_user_password(uid, src_pw_hash):
    if src_pw_hash is None:
        return False

    data = get_user_password_hash(uid)
    if not data:
        return False

    items = data.split('$')

    if len(items) == 1:
        expected_hash = items[0]
        actual_hash = util.get_hash_string(src_pw_hash, websysconf.HASH_ALGORITHM)
    elif len(items) == 3:
        expected_hash = items[0]
        salt = items[1]

        try:
            iterations = int(items[2])
        except ValueError:
            return False

        if iterations < 1 or iterations > websysconf.PASSWORD_HASH_ITERATIONS_MAX:
            return False

        actual_hash = generate_password_hash(src_pw_hash, salt, iterations)
    else:
        return False

    return actual_hash == expected_hash

def load_user_password_hash(uid):
    path = get_user_password_hash_file_path(uid)
    return util.read_text_file(path)

def save_user_password_hash(uid, src_pw_hash):
    data = generate_password_hash_string(src_pw_hash)
    path = get_user_password_hash_file_path(uid)
    util.write_file_atomically(path, data)

#------------------------------------------------------------------------------
# User note text
#------------------------------------------------------------------------------
def get_user_note_file_path(uid):
    user_dir_path = get_user_dir_path(uid)
    return os.path.join(user_dir_path, 'note.txt')

def get_user_note_text(uid):
    path = get_user_note_file_path(uid)
    text = util.read_text_file(path, '')
    return text

def save_user_note(uid, note):
    path = get_user_note_file_path(uid)
    if note == '':
        util.delete_file(path)
    else:
        util.write_file_atomically(path, note)

#------------------------------------------------------------------------------
# User Flags
#------------------------------------------------------------------------------
def is_disabled(user_info):
    return has_user_flag(user_info, U_FLG_DISABLED)

def is_expired(user_info, now):
    if has_user_flag(user_info, U_FLG_TEMPORARY_PW):
        updated_at = user_info['updated_at']
        if updated_at != 0 and round(now - updated_at) > websysconf.TEMPORARY_PW_VALIDITY_SEC:
            return True
    return False

def has_user_flag(user_info, flg):
    flags = 0
    if 'flags' in user_info:
        flags = user_info['flags']
        if util.typename(flags) == 'str':
            flags = parse_int(flags)
    if flags & flg:
        return True
    return False

def set_user_flag(flags, flg):
    if util.typename(flags) == 'str':
        flags = parse_int(flags)
    flags |= flg
    return flags

def unset_user_flag(flags, flg):
    if util.typename(flags) == 'str':
        flags = parse_int(flags)
    flags &= ~flg
    return flags

def parse_int(s):
    v = 0
    try:
        v = int(s)
    except:
        pass
    return v

#------------------------------------------------------------------------------
# User status
#------------------------------------------------------------------------------
def get_user_status_file_path(uid):
    user_dir_path = get_user_dir_path(uid)
    return os.path.join(user_dir_path, 'status.txt')

def get_default_status_info():
    data_struct = USER_STATUS_DATA_STRUCT
    info = {}
    for i in range(len(data_struct)):
        field = data_struct[i]
        name = field['name']
        default = field['default']
        info[name] = default
    return info

def create_user_status_info(uid):
    info = get_default_status_info()
    write_user_status_info(uid, info)

def load_user_status_info(uid):
    info = get_default_status_info()
    path = get_user_status_file_path(uid)

    data = util.load_properties(path, USER_STATUS_DATA_STRUCT, info)
    info = data['props']
    if data['error'] is not None:
        logger.write_system_log('ERROR', uid, 'usermgr.load_user_status_info(): ' + data['error'])

    return info

def write_user_status_info(uid, info):
    path = get_user_status_file_path(uid)
    util.save_properties(path, info, atomic=True)

# Clear login failure counter and time
@common.synchronized
def clear_login_failed(uid):
    info = load_user_status_info(uid)
    info['login_failed_count'] = 0
    info['login_failed_time'] = 0
    write_user_status_info(uid, info)
    return info

def update_user_status_info(uid, key, v):
    user_status_info = load_user_status_info(uid)
    user_status_info[key] = v
    write_user_status_info(uid, user_status_info)

#------------------------------------------------------------------------------
# Groups
#------------------------------------------------------------------------------
def get_groups_for_user(uid):
    user_info = get_user_info(uid)
    if user_info is None:
        return None
    groups = user_info['groups']
    if groups == '':
        return []
    group_list = groups.split(' ')
    return group_list
