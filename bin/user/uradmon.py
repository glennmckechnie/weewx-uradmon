# -*- coding: utf-8 -*-
#   Copyright (c) 2017 -2022 Glenn McKechnie <glenn.mckechnie@gmail.com>
#   Credit to Tom Keffer <tkeffer@gmail.com>, Matthew Wall and the core
#   weewx team, whom I've borrowed ideas and code from.
#   This code is based on the csv, pmon and cmon extensions by mwall
#
#   Mistakes are mine, corrections and or improvements welcomed
#      https://github.com/glennmckechnie/weewx-uradmon
#   and this section edited by Duane Groth
#

import json
import threading
import time
# adapt python2.7 code for python3 weewx
try:
    import urllib2
except ImportError:
    import urllib.request as urllib2

import weewx
import weewx.engine
from weeutil.weeutil import to_bool, to_int
from weewx.cheetahgenerator import SearchList

"""
https://www.uradmonitor.com/wp-content/uploads/2019/01/manual_a3_107_comp.pdf
https://www.uradmonitor.com/wp-content/uploads/2021/08/
 a3_datasheet_v109_en_compressed.pdf
"""

# add the required units
#
# FIXME - to test
# Testing with group_urad_pressure to avoid clashes with existing
# group_pressure units.
# Also using group_ion_radiation for much the same reason, although that
# doesn't appear to clash (has only one unit, with no existing conversions.)
# group_fraction exists in 4.6.0. Renaming / keeping for compatability
# group_concentration exists in 4.6.0. Renaming / keeping for compatability
# / plus extra entry.
weewx.units.obs_group_dict['uvolt'] = 'group_volt'
weewx.units.obs_group_dict['ucpm'] = 'group_ion_radiation'
weewx.units.obs_group_dict['uvoc'] = 'group_fraction'
weewx.units.obs_group_dict['uco2'] = 'group_fraction'
weewx.units.obs_group_dict['unoise'] = 'group_db'
weewx.units.obs_group_dict['uch2o'] = 'group_fraction'
weewx.units.obs_group_dict['upm25'] = 'group_concentration'
weewx.units.obs_group_dict['upm1'] = 'group_concentration'
weewx.units.obs_group_dict['upm10'] = 'group_concentration'
# The A4 reports its gases by mass, as its uRADMonitor dashboard shows: O3
# and NO2 in µg/m³, CO in mg/m³. weewx has no mg/m³, hence group_urad_mass.
# Its CH2O (µg/m³) is converted to ppm when stored, to match the A3's.
weewx.units.obs_group_dict['uo3'] = 'group_concentration'
weewx.units.obs_group_dict['uno2'] = 'group_concentration'
weewx.units.obs_group_dict['uco'] = 'group_urad_mass'
weewx.units.obs_group_dict['uptime'] = 'group_elapsed'
weewx.units.obs_group_dict['upres'] = 'group_urad_pressure'
weewx.units.obs_group_dict['utemp'] = 'group_temperature'
weewx.units.obs_group_dict['uhum'] = 'group_percent'
# The A4 reports VOC as an air quality index, a number without a unit
weewx.units.obs_group_dict['uvoc_index'] = 'group_count'

weewx.units.USUnits['group_ion_radiation'] = 'cpm'
weewx.units.USUnits['group_concentration'] = 'microgram_per_meter_cubed'
weewx.units.USUnits['group_fraction'] = 'ppm'
weewx.units.USUnits['group_urad_pressure'] = 'Pa'
weewx.units.USUnits['group_urad_mass'] = 'milligram_per_meter_cubed'

weewx.units.MetricUnits['group_ion_radiation'] = 'cpm'
weewx.units.MetricUnits['group_concentration'] = 'microgram_per_meter_cubed'
weewx.units.MetricUnits['group_fraction'] = 'ppm'
weewx.units.MetricUnits['group_urad_pressure'] = 'Pa'
weewx.units.MetricUnits['group_urad_mass'] = 'milligram_per_meter_cubed'

# possibly not needed as definitions because MetricUnits form the base of
# MetricWX?
# FIXME - to test
weewx.units.MetricWXUnits['group_ion_radiation'] = 'cpm'
weewx.units.MetricWXUnits['group_concentration'] = 'microgram_per_meter_cubed'
weewx.units.MetricWXUnits['group_fraction'] = 'ppm'
weewx.units.MetricWXUnits['group_urad_pressure'] = 'Pa'
weewx.units.MetricWXUnits['group_urad_mass'] = 'milligram_per_meter_cubed'

weewx.units.default_unit_format_dict['cpm'] = '%.0f'
weewx.units.default_unit_format_dict['ppm'] = '%.0f'
weewx.units.default_unit_format_dict['micro_sievert_hour'] = '%.2f'
weewx.units.default_unit_format_dict['Pa'] = '%.0f'
weewx.units.default_unit_format_dict['milligram_per_meter_cubed'] = '%.1f'

weewx.units.default_unit_label_dict['cpm'] = ' cpm'
weewx.units.default_unit_label_dict['ppm'] = 'ppm'
weewx.units.default_unit_label_dict['micro_sievert_hour'] = ' µSv/h'
weewx.units.default_unit_label_dict['Pa'] = 'Pa '
weewx.units.default_unit_label_dict['milligram_per_meter_cubed'] = ' mg/m³'

# weewx.units.conversionDict.update(
#         {'Pa': {'hPa': lambda x: x * 100},
#          'hPa': {'Pa': lambda x: x * 0.01}})
# FIXME ... more testing required.
weewx.units.conversionDict.update(
         {'Pa': {'inHg': lambda x: x * 0.0295299875 * 0.01,
                 'mmHg': lambda x: x * 0.0075, 'mbar': lambda x: x * 0.01,
                 'kPa': lambda x: x * 0.0001, 'hPa': lambda x: x * 0.01}})

# The value recorded from our uRADMon counters is listed as cpm, rather than
# micro_sievert/hour.
# using a factor of 1/110 for the conversion!
weewx.units.conversionDict.update(
         {'cpm': {'micro_sievert_hour': lambda x: x * 0.00909},
          'micro_sievert_hour': {'cpm': lambda x: x * 110}})

"""
cpm <to> micro_sievert_hour?

https://physics.stackexchange.com/questions/272649/how-does-a-geiger-
 counter-such-as-rd1706-converts-counts-per-minute-to-micro-s#272761

'Note 2:
In the case of your updated question in the comments, technically there isn't
really a direct equation converting counts per minute (CPM) to microsieverts
because CPM is an electron count and microsieverts is a count of bodily
damage.'

https://sapporohibaku.wordpress.com/2011/10/15/conversion-factor/

SMB values from 1/150 through to 1/360 ??
"""

urad_version = "0.2.9"


try:
    # weewx4 logging
    import weeutil.logger
    import logging
    log = logging.getLogger(__name__)

    def logdbg(msg):
        log.debug(msg)

    def loginf(msg):
        log.info(msg)

    def logerr(msg):
        log.error(msg)

except ImportError:
    # old-style weewx logging
    import syslog

    def logmsg(level, msg):
        syslog.syslog(level, 'uradmon: %s' % msg)

    def logdbg(msg):
        logmsg(syslog.LOG_DEBUG, msg)

    def loginf(msg):
        logmsg(syslog.LOG_INFO, msg)

    def logerr(msg):
        logmsg(syslog.LOG_ERR, msg)

# Database schemas. The default includes the columns for every model, so one database suits
# any unit. A database with only your model's columns can be used instead by naming its schema
# in [DataBindings] [[uradmon_binding]], eg schema = user.uradmon.schema_A3, either before the
# database is first created or to match an existing one (eg from the 1.x versions, which were
# A3 only). The startup check (dbm_check) compares the database with the schema named there.
# The A4 (type 21) isn't in the default schema, it needs schema_A4.

# default schema (include A, A3, D, & Industrial models)
schema = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('uvolt', 'INTEGER'),
    ('ucpm', 'REAL'),
    ('utemp', 'REAL'),
    ('uhum', 'REAL'),
    ('upres', 'INTEGER'),
    ('uvoc', 'INTEGER'),
    ('uco2', 'INTEGER'),
    ('unoise', 'REAL'),
    ('uch2o', 'REAL'),
    ('upm25', 'INTEGER'),
    ('uptime', 'INTEGER'),
    ('ubat', 'REAL'),     # Battery
    ('urtc', 'INTEGER'),  # RTC
    ('us1', 'REAL'),      # Industrial sensors report fractions, eg 0.18
    ('us2', 'REAL'),
    ('us3', 'REAL'),
    ('us4', 'REAL'),
    ('upm1', 'INTEGER'),
    ('upm10', 'INTEGER'),
    ('ulat', 'REAL'),
    ('ulong', 'REAL'),
    ('ualt', 'REAL'),
    ('uspeed', 'REAL'),
    ('usats', 'INTEGER')
    ]

# A3 model (type 8), and databases from the 1.x versions
schema_A3 = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('uvolt', 'INTEGER'),
    ('ucpm', 'REAL'),
    ('utemp', 'REAL'),
    ('uhum', 'REAL'),
    ('upres', 'INTEGER'),
    ('uvoc', 'INTEGER'),
    ('uco2', 'INTEGER'),
    ('unoise', 'REAL'),
    ('uch2o', 'REAL'),
    ('upm25', 'INTEGER'),
    ('uptime', 'INTEGER')
]

# A model (types 1 and 5)
schema_A = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('uvolt', 'INTEGER'),
    ('ucpm', 'REAL'),
    ('utemp', 'REAL'),
    ('uptime', 'INTEGER')
]

# D model (type 6)
# apparently the D model can be slow to respond to a json query?
schema_D = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('uvolt', 'INTEGER'),
    ('ucpm', 'REAL'),
    ('utemp', 'REAL'),
    ('uhum', 'REAL'),
    ('upres', 'INTEGER'),
    ('uvoc', 'INTEGER'),
    ('upm25', 'INTEGER'),
    ('ubat', 'REAL'),  # battery
    ('uptime', 'INTEGER'),
    ('urtc', 'INTEGER'),  # RTC
    ('ulat', 'REAL'),
    ('ulong', 'REAL'),
    ('ualt', 'REAL'),
    ('uspeed', 'REAL'),
    ('usats', 'INTEGER')
]

# A4 model (type 21). Humidity is stored as a whole number, the fraction isn't worth
# the space. Its CH2O is converted from µg/m³ to ppm, like the A3's, so uch2o is REAL. Its VOC is an air quality index, so it's stored as uvoc_index rather than
# uvoc, which other models use for their sensor's gas resistance. Its columns aren't in the default schema, adding them would break the
# startup check for existing databases, so an A4 needs this schema.
def ch2o_ugm3_to_ppm(ugm3):
    """Formaldehyde µg/m³ (A4) to ppm (A3), at 20°C and 1 atm (24.04 l/mol), the
    factor uRADMonitor's own dashboard uses. 30.031 g/mol is CH2O's molar mass."""
    if ugm3 is None:
        return None
    return round(ugm3 * 24.04 / 30.031 / 1000, 4)


schema_A4 = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('utemp', 'REAL'),
    ('uhum', 'INTEGER'),
    ('uco2', 'INTEGER'),
    ('uo3', 'INTEGER'),
    ('uno2', 'INTEGER'),
    ('uch2o', 'REAL'),
    ('uco', 'REAL'),
    ('uvoc_index', 'INTEGER'),  # VOC air quality index, not the A3's resistance
    ('upm1', 'INTEGER'),
    ('upm25', 'INTEGER'),
    ('upm10', 'INTEGER'),
    ('uvalid', 'INTEGER'),
    ('uptime', 'INTEGER'),
    ('usignal', 'INTEGER')   # WiFi signal, dBm
]

# Industrial model (type 14)
schema_ind = [
    ('dateTime', 'INTEGER NOT NULL UNIQUE PRIMARY KEY'),
    ('usUnits', 'INTEGER NOT NULL'),
    ('interval', 'INTEGER NOT NULL'),
    ('utemp', 'REAL'),
    ('uhum', 'REAL'),
    ('upres', 'INTEGER'),
    ('uvoc', 'INTEGER'),
    ('us1', 'REAL'),
    ('us2', 'REAL'),
    ('us3', 'REAL'),
    ('us4', 'REAL'),
    ('upm1', 'INTEGER'),
    ('upm25', 'INTEGER'),
    ('upm10', 'INTEGER'),
    ('unoise', 'REAL'),
    ('uptime', 'INTEGER')
]


class UradMonSkin(SearchList):

    def __init__(self, generator):
        SearchList.__init__(self, generator)

    def get_extension_list(self, timespan, db_lookup):
        """
        Skin - SLE for report generation

        #urad_all  = {db_lookup().getSql("SELECT * FROM archive ORDER BY
                                                datetime DESC LIMIT 1")}
        # uradmon: skin all = set([(1521421527, 16, 1, 379, 19.0, 19.52, 53.08,
                                          96438, 98337, 482, 0.0, 3, 1244368)])
        #loginf("skin all = %s" % urad_all)
        """
        unit_id = self.generator.skin_dict['Uradmonitor'].get(
            'unit_id', 'Enter_units_ID_Number')
        unit_model = self.generator.skin_dict['Uradmonitor'].get(
            'unit_model', 'uRADMonitor')
        unit_link = self.generator.skin_dict['Uradmonitor'].get(
            'unit_link', '\"https://www.uradmonitor.com/products/\"')

        urad_uptime_secs = db_lookup().getSql("SELECT uptime FROM archive"
                                              " ORDER BY datetime"
                                              " DESC LIMIT 1")
        try:
            loginf("urad_uptime_secs %s" % urad_uptime_secs)
        except Exception as e:
            loginf("urad_uptime not available : %s" % e)

        # convert the seconds uptime output to a human readable string for the
        # charts tool tip
        urad_uptime_str = weewx.units.ValueHelper(value_t=(
                                           urad_uptime_secs,
                                           "second", "group_deltatime"),
                                           context='long_delta',
                                           formatter=self.generator.formatter,
                                           converter=self.generator.converter)

        urad_ext = {'urad_uptime': urad_uptime_str, 'unit_id': unit_id,
                    'unit_model': unit_model, 'unit_link': unit_link,
                    'uradmon_version': urad_version}

        return [urad_ext]


class UradMon(weewx.engine.StdService):
    """
    Service to fetch data, store it in an appropriate database so that it's
    available for the above SLE

    """
    def __init__(self, engine, config_dict):
        super(UradMon, self).__init__(engine, config_dict)
        loginf('service version is %s' % urad_version)
        udict = config_dict.get('UradMon', {})

        self.udebug = to_bool(udict.get('urad_debug', False))
        self.dbm_check = to_bool(udict.get('dbm_check', True))
        self.rad_addr = udict.get('uradmon_address', '')
        # Seconds between polls of the monitor, and how long to wait for it to answer
        self.poll_interval = to_int(udict.get('poll_interval', 20))
        self.timeout = to_int(udict.get('timeout', 5))
        # The latest reading as (time it was read, values), shared with the polling thread
        self.lock = threading.Lock()
        self.latest = None
        self.missing_warned = False
        self.binding = udict.get('binding', 'archive')
        self.data_binding = udict.get('data_binding', 'uradmon_binding')
        self.dbm = self.engine.db_binder.get_manager(
            data_binding=self.data_binding, initialize=True)
        sf_int = to_int(config_dict['StdArchive'].get('archive_interval', 300))
        self.rec_interval = sf_int / 60  # convert to minute for database entry
        loginf("archive_interval in seconds is %s, minutes %s" %
               (sf_int, self.rec_interval))

        # It is possible to use the old database with v0.2.x uradmon.py however
        # the dbm schema check will fail, so a workaround is to disable it for
        # that instance. You'll also need to point the weewx.conf database
        # stanza to the old database, probably uradmon.sdb (sqlite) or
        # uradmon (mysql)
        # To disable this check add
        #   dbm_check = False
        # to the [UradMon] section in weewx.conf
        if self.dbm_check:
            # ensure schema on disk matches schema in memory
            dbcol = self. dbm.connection.columnsOf(self.dbm.table_name)
            dbm_dict = weewx.manager.get_manager_dict(
                                                  config_dict['DataBindings'],
                                                  config_dict['Databases'],
                                                  self.data_binding)
            memcol = [x[0] for x in dbm_dict['schema']]
            if dbcol != memcol:
                logerr('schema mismatch: %s != %s' % (dbcol, memcol))
                logerr('Skipping further uradmon queries until the database' +
                       ' schema mismatch is fixed. Set schema in' +
                       ' [DataBindings] [[uradmon_binding]] to the one' +
                       ' matching the database, eg user.uradmon.schema_A3' +
                       ' (also schema_A, schema_D, schema_ind), or set' +
                       ' dbm_check = False in [UradMon]')
                return
                #raise Exception('schema mismatch: %s != %s' %
                #                (dbcol, memcol))

        loginf("uRADMonitor address is %s" % self.rad_addr)
        if self.rad_addr != '':
            if self.binding == 'archive':
                loginf("Polling %s every %d seconds, timeout %d seconds" %
                       (self.rad_addr, self.poll_interval, self.timeout))
                poller = threading.Thread(target=self.poll_device, name='UradMon', daemon=True)
                poller.start()
                self.bind(weewx.NEW_ARCHIVE_RECORD, self.handle_new_archive)
            else:
                self.bind(weewx.NEW_LOOP_PACKET, self.handle_new_loop)
        else:
            loginf("No uRADMonitor address specified, skipping service")

    def poll_device(self):
        """
        Poll the uRADMonitor in a background thread, like the AirLink extension, so the engine never
        waits on the network. A failed poll isn't retried, the next poll is the retry.
        """
        while True:
            try:
                values = self.readdata()
                if values is not None:
                    with self.lock:
                        self.latest = (time.time(), values)
            except Exception as err:
                logerr("Polling %s failed: %s" % (self.rad_addr, err))
            time.sleep(self.poll_interval)

    def handle_new_archive(self, event):
        """save the latest reading to the database"""
        timestamp = event.record['dateTime']
        max_age = self.rec_interval * 60

        # Records from catching up after a restart are old, the latest reading doesn't belong to them
        if time.time() - timestamp > max_age:
            if self.udebug:
                logdbg("Skipping old archive record %s" % timestamp)
            return

        with self.lock:
            latest = self.latest

        if latest is None or time.time() - latest[0] > max_age:
            logerr("No reading from %s in the last %d seconds, nothing stored" % (self.rad_addr, max_age))
            return

        # Stored against the archive record's time, the same as the weather database
        rec = {'dateTime': timestamp,
               'usUnits': weewx.METRIC,
               'interval': self.rec_interval}
        rec.update(latest[1])

        if self.udebug:
            loginf(" record to store %s" % rec)

        # Values without a database column are silently dropped by weewx, eg an A4 with the
        # default schema. Say so once.
        missing = [k for k in rec if k not in self.dbm.sqlkeys]
        if missing and not self.missing_warned:
            self.missing_warned = True
            logerr("The database has no column for %s, so they aren't stored. Use the schema" % ', '.join(missing) +
                   " for this unit (type %s) in [DataBindings] [[uradmon_binding]], see README" % self.utype)

        self.dbm.addRecord(rec)

    def readdata(self):
        """
        Fetch one reading and return its values, or None if it failed.

        A3
         As the browser returns it...
        {"data":{ "id":"82000079","type":"8","detector":"SI29BG","voltage":384,
        "cpm":20,"temperature":23.07,"humidity":54.89,"pressure":96424,
        "voc":12648,"co2":784,"noise":44.08,"ch2o":0.01,"pm25":3,
        "uptime": 36358}}

        A
        {"data":{ "id":"11000061","type":"1","detector":"SBM20","voltage":379,
        "cpm":24,"temperature":19.50,"uptime": 67088}}
         or
        {"data":{ "id":"51000040","type":"5","detector":"SBM20",
        "cpm":21,"temperature":0.00,"uptime": 1235877}}

        D
        {"data":{"id":"6400001B","type":"6","detector":"LND712","voltage":479,
        "cpm":12,"temperature":33.56,"humidity":40.39,"pressure":100533,
        "voc":8791,"pm25":0.00,"battery":4.18,"uptime":1328,"rtc":1520246972,
        "latitude":-37.675000,"longitude":144.417000,"altitude":131.30,
        "speed":0.36,"sats":5}}

        Industrial
        ip_address/j
        {"data":{"id":"14000089","type":"14","temperature":4.78,"humidity":75.01,
        "pressure":99812,"voc":167555,"s1":0.18,"s2":0.10,"s3":0.01,"s4":0.91,
        "pm1":8,"pm25":10,"pm10":11,"noise":47.35,"uptime":384112}}

        A4
        {"data":{"id":"21FD7936","type":"21","temperature":17.95,"humidity":55.75,
        "co2":636,"o3":20,"no2":1,"ch2o":24,"co":0.5,"voc":0,"pm1":0,"pm25":0,
        "pm10":0,"valid":0,"uptime":317,"signal":-73}}
        """

        url = "http://" + self.rad_addr + "/j"

        # The monitor is reportedly sensitive to being hit too often, see
        # https://www.uradmonitor.com/topic/local-access-unit-can-fail-to-respond-to-local-json-queries/
        # so it's polled every poll_interval seconds and never retried straight away.
        try:
            _response = urllib2.urlopen(url, timeout=self.timeout)  # local = quick
            json_string = json.loads(_response.read().decode('utf-8'))
        except Exception as err:
            if self.udebug:
                logdbg("error (%s) fetching from %s" % (err, self.rad_addr))
            return None

        data = json_string["data"]

        #  from the A3 - unused values
        self.uuid = data["id"]
        self.utype = data["type"]
        self.udetect = data.get("detector")
        if self.udebug:
            logdbg(" id : %s , type : %s , detector : %s" % (self.uuid,
                                                             self.utype,
                                                             self.udetect))

        # values that are apparently optional depending on version / unit
        uvolt = data.get("voltage")
        ucpm = data.get("cpm")

        # A3 model
        if self.utype == '8':
            # only applies to early units, they had no noise sensor
            return {'uvolt': uvolt,
                    'ucpm': ucpm,
                    'utemp': data["temperature"],
                    'uhum': data["humidity"],
                    'upres': data["pressure"],
                    'uvoc': data["voc"],
                    'uco2': data["co2"],
                    'unoise': data.get("noise"),
                    'uch2o': data["ch2o"],
                    'upm25': data["pm25"],
                    'uptime': data["uptime"]}

        # A model
        if self.utype == '5' or self.utype == '1':
            return {'uvolt': uvolt,
                    'ucpm': ucpm,
                    'utemp': data["temperature"],
                    'uptime': data["uptime"]}

        # Industrial Model
        if self.utype == '14':
            return {'utemp': data["temperature"],
                    'uhum': data["humidity"],
                    'upres': data["pressure"],
                    'uvoc': data["voc"],
                    'us1': data["s1"],
                    'us2': data["s2"],
                    'us3': data["s3"],
                    'us4': data["s4"],
                    'upm1': data["pm1"],
                    'upm25': data["pm25"],
                    'upm10': data["pm10"],
                    'unoise': data["noise"],
                    'uptime': data["uptime"]}

        # D model
        if self.utype == '6':
            return {'uvolt': uvolt,
                    'ucpm': ucpm,
                    'utemp': data["temperature"],
                    'uhum': data["humidity"],
                    'upres': data["pressure"],
                    'uvoc': data["voc"],
                    'upm25': data["pm25"],
                    'ubat': data["battery"],
                    'urtc': data["rtc"],
                    'uptime': data["uptime"],
                    'ulat': data["latitude"],
                    'ulong': data["longitude"],
                    'ualt': data["altitude"],
                    'uspeed': data["speed"],
                    'usats': data["sats"]}

        # A4 model
        if self.utype == '21':
            return {'utemp': data.get("temperature"),
                    'uhum': data.get("humidity"),
                    'uco2': data.get("co2"),
                    'uo3': data.get("o3"),
                    'uno2': data.get("no2"),
                    'uch2o': ch2o_ugm3_to_ppm(data.get("ch2o")),
                    'uco': data.get("co"),
                    # An index, unlike the A3's voc (gas resistance), so it has its own column
                    'uvoc_index': data.get("voc"),
                    'upm1': data.get("pm1"),
                    'upm25': data.get("pm25"),
                    'upm10': data.get("pm10"),
                    'uvalid': data.get("valid"),
                    'uptime': data.get("uptime"),
                    'usignal': data.get("signal")}

        logerr(" Argh, no hooks! Unit is a type %s. DEBUG info follows"
               % self.utype)
        logerr(" DEBUG : json_string is %s" % json_string)
        return None
