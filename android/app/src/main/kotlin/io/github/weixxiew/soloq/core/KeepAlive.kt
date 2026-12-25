package io.github.weixxiew.soloq

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat

/** Lets downloads and copying finish when the app isn't open any more. */
class KeepAlive : Service() {
    private var awake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        try {
            ServiceCompat.startForeground(this, 2, note(this, text), if (android.os.Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0)
        } catch (error: Exception) { // Android allows only so much of this a day
            log("Not kept alive", error)
            stopSelf()
        }
        if (awake == null) awake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SoloQ:downloads").apply { acquire(3 * 3_600_000L) }
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) = stopSelf()

    override fun onDestroy() {
        awake?.let { if (it.isHeld) it.release() }
        running = false
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "downloads"
        private var running = false
        private var text = ""

        /** Null when there is nothing left to do. */
        fun show(context: Context, news: String?) {
            if (news == null) {
                if (running) context.stopService(Intent(context, KeepAlive::class.java))
                running = false
                return
            }
            if (running && news == text) return
            text = news
            if (running) context.getSystemService(NotificationManager::class.java).notify(2, note(context, news))
            else try {
                context.getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel(CHANNEL, "Downloads", NotificationManager.IMPORTANCE_LOW))
                ContextCompat.startForegroundService(context, Intent(context, KeepAlive::class.java))
                running = true
            } catch (error: Exception) { // not allowed from the background; the next time the app is open
                log("Not kept alive", error)
            }
        }

        private fun note(context: Context, text: String) = NotificationCompat.Builder(context, CHANNEL).setSmallIcon(R.drawable.ic_note).setContentTitle(text)
            .setOngoing(true).setSilent(true).setContentIntent(PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)).build()
    }
}
