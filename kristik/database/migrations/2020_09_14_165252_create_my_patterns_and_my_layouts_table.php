<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

class CreateMyPatternsAndMyLayoutsTable extends Migration
{
    /**
     * Run the migrations.
     *
     * @return void
     */
    public function up()
    {
        Schema::create('types', function (Blueprint $table) {
            $table->id();
            $table->string('type');
        });
        Schema::create('my_patterns', function (Blueprint $table) {
            $table->id();
            $table->string('name', 64);
            $table->string('url')->unique();
            $table->string('thumbnail_url')->unique();
            $table->smallInteger('width');
            $table->smallInteger('height');
            $table->foreignId('user_id')->constrained('users');
            $table->timestamps();
        });
        Schema::create('my_layouts', function (Blueprint $table) {
            $table->id();
            $table->string('name', 64);
            $table->string('url')->unique();
            $table->string('thumbnail_url')->unique();
            $table->foreignId('user_id')->constrained('users');
            $table->foreignId('type_id')->constrained('types');
            $table->timestamps();
        });
    }

    /**
     * Reverse the migrations.
     *
     * @return void
     */
    public function down()
    {
        Schema::dropIfExists('my_patterns');
        Schema::dropIfExists('my_layouts');
        Schema::dropIfExists('types');
    }
}
