

# weewx-uradmon

**Update: 17 Feb 2022**

* bump to v0.2.9, fix schema check, re-add mysql database option, log schema mismatch (and abort uradmon queries) rather than shutdown weewx.

If you are using an __existing database__ then you can manually edit the weewx.conf entries to point to uradmon.sdb (or uradmon ) rather than the newer uradmon2.sdb (uradmon2) if you want to use that historical data.

Restarting weewx will then report a schema mismatch upon start up due to the new schema (that was introduced for some of the other models) and the original schema being different. To get around this check you will need to edit and set dbm_check to False in weewx.conf (see the example below).
Weewx will continue to run, but no data from your uradmonitor will be fetched until this mismatch is fixed.

This has been tested and works on databases from 1.x versions, that used either sqlite or mysql. As always, have a fresh, working backup before risking your valuable data.


change from ...

__dbm_check = True__

to ...

__dbm_check = False__

for existing databases.

Alternatively keep the check on by telling weewx which schema your database has. As well as the default schema (every model's columns) uradmon.py has one for each model, which also suits a database from the 1.x versions (A3 only):

| Schema | Model |
| --- | --- |
| user.uradmon.schema | All models (default) |
| user.uradmon.schema_A3 | A3 (type 8), and 1.x databases |
| user.uradmon.schema_A | A (types 1 and 5) |
| user.uradmon.schema_D | D (type 6) |
| user.uradmon.schema_ind | Industrial (type 14) |
| user.uradmon.schema_A4 | A4 (type 21) - required, its columns aren't in the default schema. Its VOC is an air quality index, stored as uvoc_index |

The A4 reports ozone and NO2 in µg/m³ and CO in mg/m³, as on its uRADMonitor dashboard. Its formaldehyde is reported in µg/m³ and stored in ppm, like the A3's, so uch2o is now REAL in schema_A4. A MySQL or MariaDB A4 database created before this change needs `ALTER TABLE archive MODIFY uch2o REAL;` (SQLite stores the fractions as they are).

Set it in weewx.conf, eg for an A3...

<pre>
[DataBindings]
    [[uradmon_binding]]
        [...]
        schema = user.uradmon.schema_A3
</pre>

The uradmon skin works with any of these schemas and any model: it graphs (day, week, month and year) only the readings that have data, so each unit shows just its own sensors. Set unit_model (and unit_link) in skin.conf to name your model on the page.

A model schema can also be chosen for a fresh installation, before the database is first created, so it only has the columns your unit reports.

The Industrial sensor columns (us1, us2, us3 and us4) are now REAL rather than INTEGER, as the sensors report fractions, eg 0.18. This only affects a database created from now on. An existing database isn't changed, and dbm_check still passes as it only compares the column names. MySQL and MariaDB round a value stored in an INTEGER column to a whole number, eg 0.18 is stored as 0 and 0.91 as 1, even in strict mode. So an Industrial unit's existing MySQL or MariaDB database can be changed to keep the fractions. Back it up first, then run this against the uradmon database (eg uradmon2)...

<pre>
ALTER TABLE archive MODIFY us1 REAL, MODIFY us2 REAL, MODIFY us3 REAL, MODIFY us4 REAL;
</pre>

eg:- `mysql uradmon2 -e "ALTER TABLE archive MODIFY us1 REAL, MODIFY us2 REAL, MODIFY us3 REAL, MODIFY us4 REAL;"`

Values already rounded can't be recovered. SQLite databases don't need changing, as SQLite is loose with column types and keeps a fraction in an INTEGER column. Other models don't use these columns.

If this is a fresh installation (no previous version, nor data) then you need to do none of the above. Once weewx is restarted, uradmon will start adding data to uradmon2.sdb (sqlite), or uradmon2 (mysql)

Output of uRADMonitor units is C&deg;, cpm, Pa, ppm, ug/m^3, volts

* Add conversions for __cpm__ to __micro_sievert__
* Add Conversions for __Pa__ to __hPa__, __mbar__, __inHG__, __mmHg__
* Fix missing, b0rked en.conf entries

No release ... yet. Awaiting more feedback!
Use the [master](https://github.com/glennmckechnie/weewx-uradmon/archive/refs/heads/master.zip) from the github repo.

By default the sqlite database is used. The mysql stanza is included in weewx.conf, to use that database instead adjust [[uradmon_binding]] accordingly.


**Description**

This extension provides a Service, and a Report skin that integrates with [weewx](http://weewx.com) (weather station software).

The Service captures and stores the output from a [uradmonitor](https://www.uradmonitor.com) into a local database at the exisiting archive interval (as set in weewx.conf).
By default it captures the data from an A3 unit but it should also capture most other modules. Sqlite is the default database, mysql is also an option.
The Report will generate a seperate html page in the style of the Seasons skin. It will be located at weewx/uradmon/index.html with daily, weekly, monthly and yearly graphs as is done with the main weewx/ pages and your weather station.

***Instructions:***



1. Download the skin to your weewx machine.

    The latest working code can be found by using the following command...

    <pre>wget -O weewx-uradmon.zip https://github.com/glennmckechnie/weewx-uradmon/archive/master.zip</pre>

    This version will have the most recent updates.

    (Alternatively, it is packaged as a release under https://github.com/glennmckechnie/weewx-uradmon/releases
    This gives a fixed (in time) version. You will need to adjust the following instructions by using the filename you downloaded.)

2. Change to that directory and run the weewx extension installer for your version

   For the newer weewx versions 5.x use...

   <pre>sudo weectl extension install weewx-uradmon.zip</pre>

   For previous versions - 4.x use the following...

   <pre>sudo wee_extension --install weewx-uradmon.zip</pre>


   (or if using a release version, substitute the filename weewx-uradmon.zip with the downloaded file name (eg: v0.1.4.zip))

3. You will need to edit the main weewx.conf file and under the [Uradmon] section add the IP address of your unit.

   <pre>
    # Options for extension 'uradmon'
    [UradMon]
        #urad_debug = True
        data_binding = uradmon_binding
        uradmon_address = weewx.conf-Enter_your_network_address
        poll_interval = 20
        timeout = 5
   </pre>

   It will appear as above. Change the _weewx.conf-Enter_your_network_address_ to point to your unit, using its __IP address__ or its __Qualified name.__

   The unit is polled in a background thread every __poll_interval__ seconds (default 20), waiting up to __timeout__ seconds (default 5) for an answer. Each archive record stores the latest reading, so weewx never waits on the unit. A failed poll isn't retried straight away, the next poll is the retry. The unit is reportedly sensitive to being polled too often, so increase __poll_interval__ if it starts failing to respond.

   Next, edit the uradmon/skin.conf and in the top section there is the __unit_id__ that needs changing. Replace what is there, with yours.

   <pre>
   [Uradmonitor]
           # id of your uradmonitor device, aka unit.
           # This is the unique number allocated by the uradmonitor site and
           # can be found on your dashboard page, once you are logged in.
           unit_id = 82010071
   </pre>



4. Restart weewx

   <pre>
   sudo /etc/init.d/weewx stop

   sudo /etc/init.d/weewx start
   </pre>


5. Problems?
   Hopefully none but if there are then look at your logs - syslog and apache2/error.log. If you view them in a terminal window then you will see what's happening, as it occurs.

   (I find multitail -f /var/log/syslog /var/log/apache2/error.log works for me {adjust to suit your install} -- apt-get install multi-tail if needed)

6.To uninstall

   <pre>sudo wee_extension --uninstall uradmon</pre>

   and then restart weewx

   <pre>
   sudo /etc/init.d/weewx stop

   sudo /etc/init.d/weewx start
   </pre>

***Database options***

In its default configuration, this skin will write to an sqlite database.

To change that to a mysql database then you need a suitable database user and to make a minor alteration to the uradmon entry in weewx.conf.

For the database, the following example assumes it will be named uradmon2, and that the database user will be the weewx default user.
eg:- The following extract shows your user...

<pre>
[DatabaseTypes]
    [...]
    [[MySQL]]
        [...]
        user = weewx
</pre>
That user can now be assigned the appropriate permissions to operate the needed database.
You may need to create the user depending how you have previously setup weewx setup (the default is sqlite only, ie:-  no mysql).

<pre>
mysql -uroot -p
Enter password:

 [...]
 MariaDB [(none)]> CREATE USER 'weewx'@'localhost' IDENTIFIED BY 'weewx';
 MariaDB [(none)]> GRANT select, update, create, delete, insert ON uradmon.* to weewx@localhost;
Query OK, 0 rows affected (0.01 sec)

MariaDB [(none)]> quit;
Bye
</pre>

With the above step done you'll then need to change one of the uradmon entries that was installed by the uradmon extension into weewx.conf...

Replace the old entry __database = uradmon_sqlite__  with your new one  __database = uradmon_mysql__
eg:-

<pre>
[DataBindings]
    [[uradmon_binding]]
        [...]
        database = uradmon_mysql

</pre>
you will also need to add the following...
```
[Databases]
    [[uradmon_mysql]]
        database_name = uradmon2
        database_type = MySQL
```

Save weewx.conf and then restart weewx as per the installation instructions above, then watch your logs for any errors.
It should work seemlessly, but it always pays to check!

**Changelog**

***Update: 05 Feb 2022***

Add languages to skin - currently available from master branch only - and it is a Work In Progress!

This version is tentatively released as [v0.2.7](https://github.com/glennmckechnie/weewx-uradmon/releases).
In truth the master will be the most uptodate.

Contributions welcomed!!
See [issue #5](https://github.com/glennmckechnie/weewx-uradmon/issues/5) for a rundown on what is required

***Update: Feb 2022***

It has been reworked to include (if I've done it correctly) the A, D and Industrial units. It will detect which type based on the 'type' id returned from a json query. Currently it recognizes an A3 (type 8), an A (types 5 & 1), an Industrial (type 14) and a D model (type 6). Any other types will fall through to a syslog ERROR message with their corresponding json output. With that output we should be able to incorporate that hardware version, hopefully without any issues.

This version is not backwards compatable with the 1.5 series as it uses a different database schema. It was a case of the user hand editing the uradmon.py script to select the appropriate schema, or just having a one size fits all database with all the known fields present. I chose that later method. That's not to say that the code/database can't be tweaked to accomadate the original method but there is no reason to upgrade an existing installation to this version of the software. Nothing will be gained by it as this version is about incorporating other models.
The database is now named 'uradmon2'. Just in case and because data is precious!

Now, I don't own these extra units. If something breaks I'll need quality debug information to fix it. I will definitely need the json output from your unit. That should be available in your syslog as if it runs without finding a suitable hook, it will politely print the output there.

index.html.tmpl will need modifying if you are using anything other than an A or A3 model. Not every field contains data and therefore needs to be individually checked. The latest A3 units no longer have cpm, or volts in their output - a huge change from the original.
skin.conf will also need adjusting for the extra database fields that become available with the Industrial and D models.
The weewx documentation should cover everything you need to know about configuring the skin.conf and index.html.tmpls. It should be your first port of call to learn about tweaking weewx.

If you have a problem you can't solve. Raise it as an issue on github or contact me directly. Github issues are best as it won't get lost plus everyone will know about it.

If you fix a problem, no matter how small, then also let me known so that I can update it here.



***Update: Jun 2020***

This version has been rolled up and released as [v0.1.5](https://github.com/glennmckechnie/weewx-uradmon/releases) and is the last in its line. It is was written for, and is best suited to the A3 units.

Fix the utf-8 breakage (micros and cubes), add weewx4 logging.

This runs under python 2.7 ; it will also run under python3 as is required for weewx4.

The main change is that this weewx extension (SLE) has now been updated to capture, archive, and display the noise parameter. If your model does not capture noise, the skin will adapt by ignoring that field.

To do this the old database requires an extra field. This doesn't matter if you're doing a brand new install as it will obviously be created along with everything else. If you are upgrading though, you'll need to dump (if you want to restore your old data) and then rename (delete) your old database as uradmon will not use it in its current form.

Thanks go to evilbunny2008 and lizdodd for this enhancement.

