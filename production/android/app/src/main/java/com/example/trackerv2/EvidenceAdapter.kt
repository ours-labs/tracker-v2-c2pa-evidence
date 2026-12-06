package com.example.trackerv2.unified
import android.graphics.Color
import android.view.Gravity
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.card.MaterialCardView
class EvidenceAdapter(private val onOpen: (EvidenceItem) -> Unit) :
    RecyclerView.Adapter<EvidenceAdapter.Holder>() {
    private val items = mutableListOf<EvidenceItem>()
    fun replace(values: List<EvidenceItem>) { items.clear(); items.addAll(values); notifyDataSetChanged() }
    fun append(values: List<EvidenceItem>) { val start = items.size; items.addAll(values); notifyItemRangeInserted(start, values.size) }
    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): Holder {
        val context = parent.context
        val card = MaterialCardView(context).apply {
            layoutParams = ViewGroup.MarginLayoutParams(-1, -2).apply {
                setMargins(16.dp(context), 7.dp(context), 16.dp(context), 7.dp(context))
            }
            radius = 18.dp(context).toFloat()
            cardElevation = 2.dp(context).toFloat()
            strokeWidth = 1.dp(context)
            strokeColor = Color.rgb(53, 68, 85)
            isClickable = true
            isFocusable = true
        }
        val content = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(16.dp(context), 14.dp(context), 16.dp(context), 14.dp(context))
        }
        val time = TextView(context).apply { textSize = 17f; setTextColor(Color.WHITE) }
        val event = TextView(context).apply { textSize = 14f; setTextColor(Color.rgb(195, 211, 224)); setPadding(0, 5.dp(context), 0, 0) }
        val trusted = TextView(context).apply {
            textSize = 12f; gravity = Gravity.CENTER_VERTICAL; setPadding(0, 7.dp(context), 0, 0)
        }
        content.addView(time); content.addView(event); content.addView(trusted); card.addView(content)
        return Holder(card, time, event, trusted)
    }
    override fun onBindViewHolder(holder: Holder, position: Int) {
        val item = items[position]
        holder.time.text = formatTimestamp(item.receivedAt)
        holder.event.text = "${item.eventType}  •  ${item.deviceId}  •  ${formatBytes(item.sizeBytes)}"
        val trusted = item.c2paState == "Trusted"
        holder.trusted.text = if (trusted) "● C2PA 検証済み（Trusted）" else "● C2PA 状態: ${item.c2paState}"
        holder.trusted.setTextColor(if (trusted) Color.rgb(92, 220, 145) else Color.rgb(255, 190, 83))
        holder.card.setOnClickListener { onOpen(item) }
    }
    override fun getItemCount() = items.size
    class Holder(val card: MaterialCardView, val time: TextView, val event: TextView, val trusted: TextView) : RecyclerView.ViewHolder(card)
}
internal fun Int.dp(context: android.content.Context): Int =
    (this * context.resources.displayMetrics.density).toInt()
