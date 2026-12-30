export interface SpeechQueueItem {
  id: string;
  agentId: string;
  captionRoman: string;
  ttsText: string;
  priority: number; // higher speaks earlier
}

/** Single-speaker priority queue so two agents never talk over each other. */
export class VoicePriorityQueue {
  private items: SpeechQueueItem[] = [];
  private seq = 0;

  enqueue(item: Omit<SpeechQueueItem, "id">): SpeechQueueItem {
    const entry: SpeechQueueItem = { ...item, id: `sp-${++this.seq}` };
    this.items.push(entry);
    this.items.sort((a, b) => b.priority - a.priority);
    return entry;
  }

  next(): SpeechQueueItem | undefined {
    return this.items.shift();
  }

  clear(): void {
    this.items = [];
  }

  get size(): number {
    return this.items.length;
  }
}
