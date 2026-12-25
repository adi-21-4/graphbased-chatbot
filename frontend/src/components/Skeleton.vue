<!-- Stands in for the scheme list while an answer is on its way. -->
<template>
  <div class="border-t border-line" aria-hidden="true">
    <div v-for="i in 4" :key="i" class="flex gap-4 border-b border-line py-4 pl-9">
      <div class="flex-1 space-y-2.5 pt-1">
        <div class="skeleton h-4 w-3/5"></div>
        <div class="skeleton h-3.5 w-4/5"></div>
        <div class="skeleton h-3.5 w-2/5"></div>
      </div>
    </div>
  </div>
</template>
